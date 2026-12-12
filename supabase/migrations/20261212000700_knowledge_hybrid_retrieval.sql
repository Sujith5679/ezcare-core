-- C offline hybrid retrieval. No changes to the application API or existing read grants.
set local role ezcare_knowledge_owner;
set local search_path = knowledge_private, pg_catalog, pg_temp;

create function knowledge_private.hybrid_scope(p jsonb)
returns setof knowledge_private.visible_children language sql stable
set search_path = pg_catalog, knowledge_private, pg_temp as $fn$
    select v.* from filtered(p) v
    where jsonb_array_length(coalesce(p->'collections','[]'))=0 or exists (
        select 1 from memberships m where m.version_id=v.version_id and (p->'collections') ? m.collection)
$fn$;

create function knowledge_private.hybrid_dense(p jsonb, depth int) returns jsonb
language plpgsql stable set search_path = pg_catalog, knowledge_private, pg_temp as $fn$
declare q extensions.vector; cfg embedding_configs%rowtype; result jsonb;
begin
    select * into strict cfg from embedding_configs where id=p->>'config';
    q := (p->>'vector')::extensions.vector;
    if q is null or extensions.vector_dims(q)<>cfg.dims
        or (cfg.metric='cosine' and extensions.vector_norm(q)<=0) then
        raise exception 'incompatible hybrid query vector';
    end if;
    if p->>'action'='ann' then
        if cfg.id<>'bge-small-en-v1.5-b2' then raise exception 'hybrid ANN space unavailable'; end if;
        with ranked as materialized (
            select e.child,e.value::extensions.vector(384) OPERATOR(extensions.<=>)
                q::extensions.vector(384) as score
            from embeddings e where e.config='bge-small-en-v1.5-b2'
            order by e.value::extensions.vector(384) OPERATOR(extensions.<=>) q::extensions.vector(384)
            limit least(600,greatest(100,depth*4))
        )
        select coalesce(jsonb_agg(to_jsonb(hit) order by hit.score,hit.id),'[]') into result
        from (select v.id,v.body,r.score from ranked r join hybrid_scope(p) v on v.id=r.child
            order by r.score,v.id limit depth) hit;
    else
        select coalesce(jsonb_agg(to_jsonb(hit) order by hit.score,hit.id),'[]') into result
        from (select v.id,v.body,
              case cfg.metric when 'cosine' then e.value OPERATOR(extensions.<=>) q
                else e.value OPERATOR(extensions.<#>) q end as score
              from hybrid_scope(p) v join embeddings e on e.child=v.id and e.config=cfg.id
              order by score,v.id limit depth) hit;
    end if;
    return result;
end;
$fn$;

create function knowledge_private.hybrid_terms(p jsonb) returns jsonb
language sql stable set search_path = pg_catalog, knowledge_private, pg_temp as $fn$
    with matches as materialized (
      select lookup.term,t.code,t.label,t.aliases,t.source,t.license,t.release_sha,
        exists (select 1 from term_associations a join hybrid_scope(p) v using(section_id)
                where a.code=t.code) as associated
      from jsonb_array_elements_text(p->'lookups') lookup(term)
      join terminology t on lower(t.label)=lower(lookup.term) or t.aliases @> array[lower(lookup.term)]
          or upper(t.code)=upper(lookup.term)
    ), safe as materialized (
      select * from matches where associated or source='orphadata'
    )
    select jsonb_build_object(
      'matches', coalesce((select jsonb_agg(to_jsonb(h) order by h.term,h.code)
        from (select *,count(*) over(partition by term) as term_matches
          from safe order by term,code limit 64) h),'[]'),
      'relationships',coalesce((select jsonb_agg(to_jsonb(r) order by r.parent,r.child)
        from (select * from term_relations r where exists (select 1 from safe s
          where s.source='orphadata' and s.code in (r.parent,r.child)) order by parent,child limit 50) r),'[]'))
$fn$;

create function knowledge_private.hybrid_lexical(p jsonb, depth int) returns jsonb
language plpgsql stable set search_path = pg_catalog, knowledge_private, pg_temp as $fn$
declare input text:=p->>'query'; mode text:=p->>'lexical'; word text;
    terms tsquery; phrase tsquery; plain tsquery; result jsonb;
begin
    if length(coalesce(input,'')) not between 1 and 400 or mode not in ('plain','weighted','phrase','prefix') then
        raise exception 'invalid hybrid lexical request';
    end if;
    plain := plainto_tsquery('pg_catalog.simple',input);
    phrase := phraseto_tsquery('pg_catalog.simple',input);
    terms := case mode when 'phrase' then phrase else plain end;
    if mode='weighted' then
        terms := null;
        for word in select unnest(tsvector_to_array(to_tsvector('pg_catalog.simple',input))) limit 48 loop
            terms := coalesce(terms || plainto_tsquery('pg_catalog.simple',word),
                plainto_tsquery('pg_catalog.simple',word));
        end loop;
    elsif mode='prefix' then
        if input !~ '^[A-Za-z0-9]{4,30}[*]$' then raise exception 'invalid explicit prefix'; end if;
        terms := to_tsquery('pg_catalog.simple',left(input,-1) || ':*');
    end if;
    with lexical_hits as materialized (
        select id from children where lexemes @@ terms
    ), scoped_terms as materialized (
        select distinct a.section_id from jsonb_array_elements_text(p->'codes') c(code)
        join term_associations a on a.code=c.code
    )
    select coalesce(jsonb_agg(to_jsonb(hit) order by hit.score desc,hit.id),'[]') into result
    from (
      select v.id,v.body,
        case when v.lexemes @@ terms then ts_rank_cd(v.lexemes,terms,32) else 0 end
        + case when mode='weighted' then
          (case when v.lexemes @@ phrase then 0.6 when v.lexemes @@ plain then 0.3 else 0 end)
          + (case when to_tsvector('pg_catalog.simple',v.title) @@ terms then 0.10 else 0 end)
          + (case when to_tsvector('pg_catalog.simple',v.heading) @@ terms then 0.15 else 0 end)
          else 0 end
        + case when s.section_id is not null then 0.7 else 0 end as score
      from hybrid_scope(p) v left join scoped_terms s using(section_id)
        left join lexical_hits l on l.id=v.id
      where l.id is not null or s.section_id is not null
      order by score desc,v.id limit depth
    ) hit;
    return result;
end;
$fn$;

create function knowledge_private.hybrid(p jsonb) returns jsonb
language plpgsql stable security definer set search_path = pg_catalog, knowledge_private, pg_temp as $fn$
declare action text:=p->>'action'; depth int:=coalesce((p->>'k')::int,100);
    stamp text; manifest text; snapshot text; outcome jsonb; started timestamptz:=clock_timestamp();
begin
    if depth not between 1 and 100 or coalesce(jsonb_array_length(p->'collections'),0)>7
        or coalesce(jsonb_array_length(p->'lookups'),0)>24 or coalesce(jsonb_array_length(p->'codes'),0)>8
        or coalesce(jsonb_array_length(p->'ids'),0)>100 then
        raise exception 'hybrid request exceeds pilot bounds';
    end if;
    select a.stamp,i.id into stamp,manifest from authority a join index_versions i on i.authority_stamp=a.stamp
        join active_indexes x on (x.idx,x.config)=(i.id,i.config)
        where i.config=p->>'config' and i.state='ready';
    if stamp is null or stamp is distinct from p->>'authority' then
        raise exception 'hybrid retrieval requires a current active manifest';
    end if;
    select encode(sha256(convert_to(stamp||manifest||coalesce(string_agg(doc,',' order by doc),''),'UTF8')),'hex')
        into snapshot from denied_documents;
    if action<>'state' and snapshot is distinct from p->>'snapshot' then
        raise exception 'hybrid retrieval snapshot changed';
    end if;
    case action
        when 'state' then
            select jsonb_build_object('collections',read('{"action":"inventory"}'),
               'denied_count',(select count(*) from denied_documents),
               'eligible_sections_without_children',(select count(*) from sections where version_id in
                   (select version_id from index_documents where idx=manifest))
                 -(select count(distinct section_id) from visible_children where index_id=manifest))
                into outcome;
        when 'ann','exact' then outcome:=hybrid_dense(p,depth);
        when 'lexical' then outcome:=hybrid_lexical(p,depth);
        when 'terms' then outcome:=hybrid_terms(p);
        when 'assert' then outcome:='true'::jsonb;
        when 'context' then
            select coalesce(jsonb_agg(to_jsonb(hit) order by hit.position),'[]') into outcome
            from (
                select wanted.position,v.id,v.doc,v.source,v.version,v.version_id,v.section_id,v.ordinal,
                    v.title,v.heading,v.body,v.sha,v.license,v.clinical_review,v.start_at,v.end_at,
                    v.specialty,v.evidence,v.jurisdiction,v.parent,v.pstart,v.pend,v.provenance,
                    par.tokens as parent_tokens,
                    substring(s.body from v.pstart+1 for v.pend-v.pstart) as parent_text,
                    (select jsonb_agg(m.collection order by m.collection)
                      from memberships m where m.version_id=v.version_id) as collections
                from jsonb_array_elements_text(p->'ids') with ordinality wanted(id,position)
                join hybrid_scope(p) v on v.id=wanted.id join sections s on s.id=v.section_id
                join parents par on par.id=v.parent
            ) hit;
        when 'ranges' then
            select coalesce(jsonb_agg(jsonb_build_array(v.doc,v.version,v.ordinal,v.start_at,v.end_at,
                v.pstart,v.pend,v.id,v.sha) order by v.id),'[]') into outcome from hybrid_scope(p) v;
        else raise exception 'unknown offline hybrid operation';
    end case;
    return jsonb_build_object('manifest',manifest,'snapshot',snapshot,'result',outcome,
        'server_ms',extract(epoch from clock_timestamp()-started)*1000);
end;
$fn$;

revoke execute on function knowledge_private.hybrid(jsonb) from public,anon,authenticated,authenticator,service_role;
grant execute on function knowledge_private.hybrid(jsonb) to ezcare_knowledge_read;
reset role;
