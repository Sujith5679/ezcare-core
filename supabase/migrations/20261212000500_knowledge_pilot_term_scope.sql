set local role ezcare_knowledge_owner;
set local search_path = knowledge_private, pg_catalog, pg_temp;

create or replace function knowledge_private.read(p jsonb) returns jsonb
language plpgsql stable security definer set search_path = pg_catalog, knowledge_private, pg_temp as $fn$
declare matches jsonb;
begin
    if p->>'action' = 'terminology' then
        if length(coalesce(p->>'query','')) not between 1 and 400 then
            raise exception 'terminology query outside pilot bound';
        end if;
        select coalesce(jsonb_agg(to_jsonb(hit)),'[]') into matches from (
            select t.* from terminology t
            where (upper(t.code)=upper(p->>'query') or lower(t.label)=lower(p->>'query')
                or t.aliases @> array[lower(p->>'query')])
              and (t.source='orphadata' or (
                exists (select 1 from authority a where a.stamp=p->>'authority')
                and exists (select 1 from term_associations link
                    join visible_children v using (section_id) where link.code=t.code)
              ))
            order by t.code limit 20
        ) hit;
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
reset role;
