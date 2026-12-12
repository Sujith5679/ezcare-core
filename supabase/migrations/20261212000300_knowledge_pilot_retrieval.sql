set local role ezcare_knowledge_owner;
set local search_path = knowledge_private, pg_catalog, pg_temp;

create view knowledge_private.visible_children as
select i.id as index_id, i.config, ch.id, d.id as doc, d.source, v.id as version_id, v.version,
    v.title, v.specialty, v.evidence, v.jurisdiction, v.license, v.clinical_review, v.provenance,
    s.id as section_id, s.ordinal, s.heading, ch.parent, ch.start_at, ch.end_at, ch.body,
    ch.sha, ch.lexemes, par.start_at as pstart, par.end_at as pend
from active_indexes a join index_versions i on (i.id,i.config)=(a.idx,a.config)
join authority auth on auth.stamp=i.authority_stamp
join index_documents m on m.idx=i.id and m.loaded
join findings f on f.doc=m.doc and f.accepted and (f.version,f.finding)=(m.version,m.finding)
join document_versions v on (v.id,v.doc)=(m.version_id,m.doc)
join documents d on d.id=v.doc
join sections s on s.version_id=v.id
join children ch on ch.section_id=s.id and ch.layout=i.layout
join parents par on (par.id,par.section_id,par.layout)=(ch.parent,s.id,i.layout)
where i.state='ready' and not exists (select 1 from denied_documents x where x.doc=d.id);

create function knowledge_private.filtered(p jsonb) returns setof knowledge_private.visible_children
language sql stable set search_path = pg_catalog, knowledge_private, pg_temp as $fn$
    select v.* from visible_children v
    where v.config=p->>'config'
        and (p->>'specialty' is null or v.specialty=p->>'specialty')
        and (p->>'evidence' is null or v.evidence=p->>'evidence')
        and (p->>'source' is null or v.source=p->>'source')
        and (p->>'jurisdiction' is null or v.jurisdiction=p->>'jurisdiction')
        and (p->>'version' is null or v.version=p->>'version')
        and (p->>'collection' is null or exists (
            select 1 from memberships m where m.version_id=v.version_id and m.collection=p->>'collection'))
$fn$;

create function knowledge_private.read(p jsonb) returns jsonb
language plpgsql stable security definer set search_path = pg_catalog, knowledge_private, pg_temp as $fn$
declare action text := p->>'action'; q extensions.vector; k int := coalesce((p->>'k')::int,10);
    cfg record; query tsquery; result jsonb;
begin
    if action='inventory' then
        return (select jsonb_agg(jsonb_build_object('id',c.id,'availability',c.availability,
            'documents',(select count(distinct v.doc) from visible_children v
                join memberships m on m.version_id=v.version_id where m.collection=c.id)) order by c.id)
            from collections c);
    elsif action='models' then
        return (select coalesce(jsonb_agg(to_jsonb(e) order by id),'[]') from embedding_configs e);
    elsif action='stats' then
        return jsonb_build_object(
            'active', (select coalesce(jsonb_agg(to_jsonb(a)),'[]') from active_indexes a),
            'versions',(select coalesce(jsonb_agg(to_jsonb(i) order by i.created_at),'[]') from index_versions i),
            'documents',(select count(distinct doc) from visible_children),
            'sections',(select count(distinct section_id) from visible_children),
            'parents',(select count(distinct parent) from visible_children),
            'children',(select count(distinct id) from visible_children),
            'embeddings',(select count(*) from embeddings),
            'terms',(select count(*) from terminology),
            'relationships',(select count(*) from term_relations),
            'denied',(select coalesce(jsonb_agg(d.doc),'[]') from denied_documents d),
            'bytes',(select jsonb_object_agg(c.relname,pg_total_relation_size(c.oid)) from pg_class c
                join pg_namespace n on n.oid=c.relnamespace where n.nspname='knowledge_private'
                and c.relkind in ('r','i')));
    elsif action='terminology' then
        return (select coalesce(jsonb_agg(to_jsonb(hit)),'[]') from (
            select t.* from terminology t where t.code=p->>'query' or lower(t.label)=lower(p->>'query')
                or t.aliases @> array[lower(p->>'query')]
            order by t.code limit 20
        ) hit);
    end if;
    if not exists (select 1 from authority a where a.stamp=p->>'authority') then
        raise exception 'knowledge authority missing or stale';
    end if;
    if k not between 1 and 50 then raise exception 'top-k outside pilot bound'; end if;
    if action='inspect' then
        return (select coalesce(jsonb_agg(to_jsonb(outcome)),'[]') from (
            select v.id,v.doc,v.source,v.version,v.ordinal,v.title,v.heading,v.body,v.sha,v.provenance,
                v.license,v.clinical_review,v.start_at,v.end_at,v.parent,v.pstart,v.pend,
                substring(s.body from v.pstart+1 for v.pend-v.pstart) as parent_text,
                (select jsonb_agg(t.code order by t.code) from term_associations t where t.section_id=s.id)
                    as terminology
            from filtered(p) v join sections s on s.id=v.section_id
            where (p->>'chunk' is not null and v.id=p->>'chunk')
                or (p->>'doc' is not null and v.doc=p->>'doc')
            order by v.ordinal,v.start_at,v.id limit k
        ) outcome);
    elsif action='lexical' then
        query := plainto_tsquery('pg_catalog.simple'::regconfig,p->>'query');
        return (select coalesce(jsonb_agg(to_jsonb(outcome)),'[]') from (
            select v.id,v.doc,v.source,v.version,v.ordinal,v.title,v.heading,v.body,v.sha,v.provenance,
                v.license,v.clinical_review,v.start_at,v.end_at,v.parent,
                ts_rank_cd(v.lexemes,query) as score
            from filtered(p) v where v.lexemes @@ query order by score desc,v.id limit k
        ) outcome);
    elsif action in ('exact','approx') then
        select * into strict cfg from embedding_configs where id=p->>'config';
        q := (p->>'vector')::extensions.vector;
        if q is null or extensions.vector_dims(q)<>cfg.dims
            or (cfg.metric='cosine' and extensions.vector_norm(q)<=0) then
            raise exception 'query vector is incompatible with the registered configuration';
        end if;
        if action='approx' then
            if cfg.id <> 'bge-small-en-v1.5-b2' then raise exception 'no approximate index for that space'; end if;
            with eligible as materialized (select * from filtered(p)),
            ranked as materialized (
                select e.child,e.value::extensions.vector(384) OPERATOR(extensions.<=>)
                    q::extensions.vector(384) as distance from embeddings e
                where e.config='bge-small-en-v1.5-b2'
                    and exists (select 1 from eligible v where v.id=e.child)
                order by e.value::extensions.vector(384) OPERATOR(extensions.<=>)
                    q::extensions.vector(384) limit k
            )
            select coalesce(jsonb_agg(to_jsonb(hit) order by hit.distance,hit.id),'[]') into result from (
                select v.id,v.doc,v.source,v.version,v.ordinal,v.title,v.heading,v.body,v.sha,v.provenance,
                    v.license,v.clinical_review,v.start_at,v.end_at,v.parent,r.distance
                from ranked r join eligible v on v.id=r.child
            ) hit;
        else
            select coalesce(jsonb_agg(to_jsonb(hit) order by hit.distance,hit.id),'[]') into result from (
                select v.id,v.doc,v.source,v.version,v.ordinal,v.title,v.heading,v.body,v.sha,v.provenance,
                    v.license,v.clinical_review,v.start_at,v.end_at,v.parent,
                    case cfg.metric when 'cosine' then e.value OPERATOR(extensions.<=>) q
                        else e.value OPERATOR(extensions.<#>) q end as distance
                from filtered(p) v join embeddings e on e.child=v.id and e.config=cfg.id
                order by distance,v.id limit k
            ) hit;
        end if;
        return result;
    end if;
    raise exception 'unknown offline retrieval operation';
end;
$fn$;

grant execute on function knowledge_private.read(jsonb) to ezcare_knowledge_read;
revoke all on all tables in schema knowledge_private from public, anon, authenticated, service_role, authenticator,
    ezcare_knowledge_ingest, ezcare_knowledge_read;
reset role;
