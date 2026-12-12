set local role ezcare_knowledge_owner;
set local search_path = knowledge_private, pg_catalog, pg_temp;

create function knowledge_private.approximate(p jsonb) returns jsonb
language plpgsql stable set search_path = pg_catalog, knowledge_private, pg_temp as $fn$
declare q extensions.vector; k int := coalesce((p->>'k')::int,10); result jsonb;
begin
    if k not between 1 and 50
        or p->>'config' is distinct from 'bge-small-en-v1.5-b2'
        or not exists (select 1 from authority where stamp=p->>'authority') then
        raise exception 'approximate retrieval requires the current registered pilot';
    end if;
    q := (p->>'vector')::extensions.vector;
    if q is null or extensions.vector_dims(q)<>384 or extensions.vector_norm(q)<=0 then
        raise exception 'query vector is incompatible with the registered configuration';
    end if;
    with ranked as materialized (
        select e.child,e.value::extensions.vector(384) OPERATOR(extensions.<=>)
            q::extensions.vector(384) as distance from embeddings e
        where e.config='bge-small-en-v1.5-b2'
        order by e.value::extensions.vector(384) OPERATOR(extensions.<=>)
            q::extensions.vector(384)
        limit least(600,greatest(100,k*20))
    )
    select coalesce(jsonb_agg(to_jsonb(hit) order by hit.distance,hit.id),'[]') into result from (
        select v.id,v.doc,v.source,v.version,v.ordinal,v.title,v.heading,v.body,v.sha,v.provenance,
            v.license,v.clinical_review,v.start_at,v.end_at,v.parent,r.distance
        from ranked r join filtered(p) v on v.id=r.child
        order by r.distance,v.id limit k
    ) hit;
    return result;
end;
$fn$;

alter function knowledge_private.read(jsonb) rename to read_with_terms;
revoke execute on function knowledge_private.read_with_terms(jsonb) from ezcare_knowledge_read;
create function knowledge_private.read(p jsonb) returns jsonb
language plpgsql stable security definer set search_path = pg_catalog, knowledge_private, pg_temp as $fn$
begin
    if p->>'action'='approx' then
        return approximate(p);
    end if;
    return read_with_terms(p);
end;
$fn$;
grant execute on function knowledge_private.read(jsonb) to ezcare_knowledge_read;
reset role;
