set local role ezcare_knowledge_owner;
set local search_path = knowledge_private, pg_catalog, pg_temp;

alter function knowledge_private.control(jsonb) rename to control_internal;
revoke execute on function knowledge_private.control_internal(jsonb) from ezcare_knowledge_ingest;

create function knowledge_private.control(p jsonb) returns jsonb
language plpgsql security definer set search_path = pg_catalog, knowledge_private, pg_temp as $fn$
begin
    if p->>'action' in ('activate','rollback') then
        perform pg_advisory_xact_lock(20261212, 201);
        if not exists (select 1 from authority where stamp=p->>'authority') then
            raise exception 'activation requires current source authority';
        end if;
    end if;
    return control_internal(p);
end;
$fn$;
grant execute on function knowledge_private.control(jsonb) to ezcare_knowledge_ingest;

alter function knowledge_private.read(jsonb) rename to read_internal;
revoke execute on function knowledge_private.read_internal(jsonb) from ezcare_knowledge_read;

create function knowledge_private.read(p jsonb) returns jsonb
language plpgsql stable security definer set search_path = pg_catalog, knowledge_private, pg_temp as $fn$
declare matches jsonb;
begin
    if p->>'action' = 'terminology' then
        if length(coalesce(p->>'query','')) not between 1 and 400 then
            raise exception 'terminology query outside pilot bound';
        end if;
        matches := read_internal(p);
        return jsonb_build_object('results',matches,'relationships',(
            select coalesce(jsonb_agg(to_jsonb(r)),'[]') from (
                select rel.* from term_relations rel where exists (
                    select 1 from jsonb_array_elements(matches) t
                    where t->>'code' in (rel.parent,rel.child)
                ) order by rel.parent,rel.child limit 50
            ) r
        ));
    end if;
    return read_internal(p);
end;
$fn$;
grant execute on function knowledge_private.read(jsonb) to ezcare_knowledge_read;
reset role;
