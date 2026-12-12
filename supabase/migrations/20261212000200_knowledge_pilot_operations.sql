set local role ezcare_knowledge_owner;
set local search_path = knowledge_private, pg_catalog, pg_temp;

create function knowledge_private.control(p jsonb) returns jsonb
language plpgsql security definer set search_path = pg_catalog, knowledge_private, pg_temp as $fn$
declare action text := p->>'action'; key sha256_text; model text; v record;
begin
    perform pg_advisory_xact_lock(20261212, 201);
    if action = 'sync' then
        if jsonb_array_length(p->'observations') <> (select count(*) from approved_cohort)
            or (select count(distinct x->>'doc') from jsonb_array_elements(p->'observations') x)
                <> (select count(*) from approved_cohort) then
            raise exception 'incomplete knowledge authority';
        end if;
        insert into findings
        select x->>'doc',x->>'version',x->>'finding',x->>'state',x->'reasons',(x->>'accepted')::boolean
        from jsonb_array_elements(p->'observations') x
        on conflict (doc) do update set version=excluded.version, finding=excluded.finding,
            state=excluded.state,reasons=excluded.reasons,accepted=excluded.accepted;
        insert into authority values (true,p->>'authority')
        on conflict (singleton) do update set stamp=excluded.stamp;
        return jsonb_build_object('authority',p->'authority');
    elsif action = 'deny' then
        if length(coalesce(p->>'reason','')) not between 1 and 160 then
            raise exception 'a bounded exclusion reason is required';
        end if;
        insert into denied_documents(doc,reason) values(p->>'doc',p->>'reason') on conflict do nothing;
        return jsonb_build_object('denied',p->'doc');
    elsif action = 'terms' then
        insert into sources values ('orphadata'), ('source_identifiers') on conflict do nothing;
        insert into terminology
        select x->>'code',x->>'source',x->>'label',
            array(select jsonb_array_elements_text(x->'aliases')),x->>'release',x->>'license'
        from jsonb_array_elements(p->'terms') x on conflict do nothing;
        insert into term_relations
        select x->>'parent',x->>'child',x->>'release',x->>'relation'
        from jsonb_array_elements(p->'relationships') x on conflict do nothing;
        return jsonb_build_object('terms',(select count(*) from terminology),
                                  'relationships',(select count(*) from term_relations));
    end if;
    key := p->>'index';
    if action = 'begin' then
        if not exists (select 1 from authority where stamp=p->>'authority') then
            raise exception 'knowledge authority changed';
        end if;
        insert into embedding_configs
        select x->>'id',(x->>'dimension')::smallint,x->>'metric',x->'contract'
        from jsonb_array_elements(p->'configs') x on conflict do nothing;
        if exists (select 1 from jsonb_array_elements(p->'configs') x
            join embedding_configs e on e.id=x->>'id'
            where (e.dims,e.metric,e.contract) is distinct from
                ((x->>'dimension')::smallint,x->>'metric',x->'contract')) then
            raise exception 'embedding configuration changed';
        end if;
        insert into layouts values (p->>'layout',(p->'contract'->>'child')::int,
            (p->'contract'->>'parent')::int,(p->'contract'->>'overlap')::int,p->'contract')
        on conflict do nothing;
        insert into index_versions(id,layout,config,authority_stamp)
        values (key,p->>'layout',p->>'config',p->>'authority')
        on conflict do nothing;
        if not exists (select 1 from index_versions i
            where i.id=key and i.layout=p->>'layout' and i.config=p->>'config'
                and i.authority_stamp=p->>'authority' and i.state<>'invalidated') then
            raise exception 'index manifest disagrees with the registered version';
        end if;
        if jsonb_array_length(p->'targets') not between 1 and 200 or exists (
            select 1 from jsonb_array_elements(p->'targets') x
            left join findings f on f.doc=x->>'doc'
            where f.doc is null or not f.accepted
                or (f.version,f.finding) is distinct from (x->>'version',x->>'finding')
                or exists (select 1 from denied_documents d where d.doc=f.doc)
        ) then raise exception 'a staging target is outside current eligibility'; end if;
        insert into index_documents(idx,doc,version_id,version,finding,sections,children)
        select key,x->>'doc',x->>'id',x->>'version',x->>'finding',
            (x->>'sections')::int,(x->>'children')::int
        from jsonb_array_elements(p->'targets') x on conflict do nothing;
        if (select count(*) from index_documents d where d.idx=key) <> jsonb_array_length(p->'targets')
            or exists (select 1 from jsonb_array_elements(p->'targets') x join index_documents d
                on d.idx=key and d.doc=x->>'doc' where
                (d.version_id,d.version,d.finding,d.sections,d.children) is distinct from
                (x->>'id',x->>'version',x->>'finding',(x->>'sections')::int,(x->>'children')::int)) then
            raise exception 'staging targets changed';
        end if;
    elsif action in ('activate','rollback') then
        select * into strict v from index_versions where id=key;
        if v.state = 'invalidated' or not exists (select 1 from authority where stamp=v.authority_stamp)
            or (action='rollback' and v.state<>'ready') or exists (
                select 1 from index_documents d left join findings f on f.doc=d.doc
                where d.idx=key and (not d.loaded or not coalesce(f.accepted,false)
                    or (f.version,f.finding) is distinct from (d.version,d.finding)
                    or exists (select 1 from denied_documents denied where denied.doc=d.doc))
            ) or not exists (select 1 from index_documents d where d.idx=key) then
            raise exception 'index is incomplete, stale or restricted';
        end if;
        update index_versions set state='ready' where id=key;
        insert into active_indexes values(v.config,key) on conflict (config) do update set idx=excluded.idx;
    elsif action = 'invalidate' then
        select i.config into strict model from index_versions i where id=key;
        delete from active_indexes where config=model and idx=key;
        update index_versions set state='invalidated' where id=key;
    else
        raise exception 'unknown knowledge maintenance operation';
    end if;
    insert into indexing_runs(idx,action) values(key,action);
    return jsonb_build_object('index',key,'action',action,
        'loaded', (select count(*) from index_documents d where d.idx=key and d.loaded));
end;
$fn$;

create function knowledge_private.stage(p jsonb) returns jsonb
language plpgsql security definer set search_path = pg_catalog, knowledge_private, pg_temp as $fn$
declare ix record; target record; cfg record; document jsonb := p->'document'; part jsonb;
    key sha256_text; n int; actual int;
begin
    perform pg_advisory_xact_lock(20261212, 201);
    select * into strict ix from index_versions where id=p->>'index';
    select * into strict target from index_documents where idx=ix.id and doc=document->>'doc';
    if target.loaded and ix.state<>'invalidated' then
        return jsonb_build_object('reused_document',target.doc);
    end if;
    if ix.state <> 'staging' or ix.authority_stamp <> p->>'authority'
        or not exists (select 1 from authority where stamp=ix.authority_stamp)
        or not exists (select 1 from findings f where f.doc=target.doc and f.accepted
            and (f.version,f.finding)=(target.version,target.finding))
        or exists (select 1 from denied_documents d where d.doc=target.doc)
        or (target.version_id,target.version,target.finding) is distinct from
            (document->>'id',document->>'version',document->>'finding')
        or target.sections <> jsonb_array_length(document->'sections') then
        raise exception 'staged document falls outside the validated source scope';
    end if;
    select * into strict cfg from embedding_configs where id=ix.config;
    insert into sources values(document->>'source') on conflict do nothing;
    insert into documents values(target.doc,document->>'source') on conflict do nothing;
    if not exists (select 1 from documents d where d.id=target.doc and d.source=document->>'source') then
        raise exception 'document source changed';
    end if;
    insert into document_versions
    values(target.version_id,target.doc,target.version,target.finding,document->>'cleaned_sha',
        document->>'license',document->>'clinical_review',document->>'title',document->>'specialty',
        document->>'evidence',document->>'jurisdiction',document->'reference')
    on conflict do nothing;
    insert into memberships
    select target.version_id,c.id from jsonb_array_elements_text(document->'collections') names(id)
    join collections c on c.id=names.id and c.availability='eligible_only'
    on conflict do nothing;
    get diagnostics n = row_count;
    if n=0 and not exists (select 1 from memberships where version_id=target.version_id) then
        raise exception 'no approved collection for this document';
    end if;
    actual := 0;
    for part in select value from jsonb_array_elements(document->'sections') loop
        key := part->>'id';
        insert into sections values(key,target.version_id,(part->>'ordinal')::int,
            part->>'role',part->>'heading',part->>'body',part->>'sha') on conflict do nothing;
        if not exists (select 1 from sections s where s.id=key and s.version_id=target.version_id
            and s.sha=part->>'sha' and s.body=part->>'body') then
            raise exception 'section hash or version changed';
        end if;
        if exists (select 1 from jsonb_array_elements(part->'children') c
            join layouts l on l.id=ix.layout where
            (c->>'pstart')::int < 0 or (c->>'pstart')::int > (c->>'start')::int
            or (c->>'start')::int >= (c->>'end')::int or (c->>'end')::int > (c->>'pend')::int
            or (c->>'pend')::int > length(part->>'body')
            or (c->>'tokens')::int > l.child_tokens or (c->>'parent_tokens')::int > l.parent_tokens
            or substring(part->>'body' from (c->>'start')::int+1 for (c->>'end')::int-(c->>'start')::int)
                is distinct from c->>'body') then
            raise exception 'child or parent is outside its eligible section';
        end if;
        insert into parents
        select distinct c->>'parent',key,ix.layout,(c->>'pstart')::int,(c->>'pend')::int,(c->>'parent_tokens')::int
        from jsonb_array_elements(part->'children') c on conflict do nothing;
        insert into children(id,section_id,layout,parent,start_at,end_at,tokens,body,sha)
        select c->>'id',key,ix.layout,c->>'parent',(c->>'start')::int,(c->>'end')::int,
            (c->>'tokens')::int,c->>'body',c->>'sha'
        from jsonb_array_elements(part->'children') c on conflict do nothing;
        insert into embeddings
        select cfg.id,cfg.dims,cfg.metric,c->>'id',c->>'sha',c->>'input_sha',
            (c->>'vector')::extensions.vector
        from jsonb_array_elements(part->'children') c on conflict do nothing;
        if exists (select 1 from jsonb_array_elements(part->'children') c
            left join children ch on ch.id=c->>'id' and ch.section_id=key and ch.layout=ix.layout
            left join embeddings e on e.child=ch.id and e.config=cfg.id
            where e.child is null or e.input_sha is distinct from c->>'input_sha'
                or ch.sha is distinct from c->>'sha'
                or e.value::text is distinct from ((c->>'vector')::extensions.vector)::text) then
            raise exception 'child identity conflicts with a stored vector';
        end if;
        insert into term_associations
        select key,t.code from jsonb_array_elements_text(coalesce(part->'codes','[]')) x(code)
        join terminology t using(code) where strpos(part->>'body',t.code)>0 on conflict do nothing;
        actual := actual + jsonb_array_length(part->'children');
    end loop;
    select count(*) into n from sections where version_id=target.version_id;
    if actual <> target.children or n <> target.sections
        or (select count(*) from sections s join children c on c.section_id=s.id
            join embeddings e on e.child=c.id and e.config=cfg.id
            where s.version_id=target.version_id and c.layout=ix.layout) <> target.children then
        raise exception 'staged document counts disagree with its manifest';
    end if;
    update index_documents set loaded=true where idx=ix.id and doc=target.doc;
    return jsonb_build_object('loaded_document',target.doc,'children',actual);
end;
$fn$;

grant execute on function knowledge_private.control(jsonb), knowledge_private.stage(jsonb)
to ezcare_knowledge_ingest;
reset role;
