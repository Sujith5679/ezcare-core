-- Retain the offer receipt independently of mutable assignment idempotency.
do $$ begin if current_database()<>'ezcare_clinical_synthetic' then raise exception 'Isolated database required'; end if; end $$;
set local role ezcare_source_owner;
alter table source_private.packets add column offered boolean not null default false;
alter function source_private.dispatch(jsonb) rename to lifecycle_dispatch_e2;
revoke execute on function source_private.lifecycle_dispatch_e2(jsonb) from ezcare_source_runtime;
create function source_private.dispatch(p jsonb) returns jsonb language plpgsql security definer set search_path=pg_catalog as $$
declare b jsonb:=p->'body'; s source_private.packets;
begin
 if p->>'action'='offered' then
  if care_private.kind()<>'doctor' or care_private.actor() is null then raise insufficient_privilege; end if;
  select * into s from source_private.packets where id=(b->>'id')::uuid for update;
  if s.id is null or not source_private.fresh(s) or s.draft is null or s.case_id is distinct from (b->>'case_id')::uuid then raise serialization_failure; end if;
  update source_private.packets set offered=true where id=s.id;
  return '{"offered":true}'::jsonb;
 end if;
 return source_private.lifecycle_dispatch_e2(p);
end $$;
grant execute on function source_private.dispatch(jsonb) to ezcare_source_runtime;
reset role;
