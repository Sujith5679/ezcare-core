-- Additive correction fences for retained sources. No amendment of installed SQL.
do $$ begin if current_database()<>'ezcare_clinical_synthetic' then raise exception 'Isolated database required'; end if; end $$;
grant update(id) on memory_private.profiles,family_private.profiles to ezcare_source_owner;
create policy retained_source_lock on memory_private.profiles for update to ezcare_source_owner
 using(owner=care_private.actor() or exists(select 1 from source_private.packets p where p.memory_profile=profiles.id)) with check(false);
create policy retained_source_lock on family_private.profiles for update to ezcare_source_owner
 using(owner=care_private.actor() or exists(select 1 from source_private.packets p where p.profile=profiles.id)) with check(false);
set local role ezcare_source_owner;
alter function source_private.dispatch(jsonb) rename to base_dispatch_e1;
revoke execute on function source_private.base_dispatch_e1(jsonb) from ezcare_source_runtime;
create function source_private.dispatch(p jsonb) returns jsonb language plpgsql security definer set search_path=pg_catalog as $$
declare a uuid:=care_private.actor(); op text:=p->>'action'; b jsonb:=p->'body'; s source_private.packets; r record;
begin
 if a is null then raise insufficient_privilege; end if;
 if op in ('invalidate_intake','invalidate_document') then
  if care_private.kind()<>'patient' then raise insufficient_privilege; end if;
  perform set_config('ezcare.family_context',(care_private.ctx()||jsonb_build_object('family_revision',care_private.ctx()->'scope_revision'))::text,true);
  perform family_private.lock_memory_scope();
  for r in update source_private.packets set active=false,draft=null,snapshot='{}',revision=revision+1
   where patient=a and profile=(care_private.ctx()->>'profile')::uuid and active and
   ((op='invalidate_intake' and snapshot->>'conversation'=b->>'conversation' and snapshot->>'intake_sha256' is distinct from b->>'intake_sha256')
    or(op='invalidate_document' and exists(select 1 from jsonb_array_elements(snapshot->'reports') x where x->>'document_id'=b->>'document_id')))
   returning id,revision loop
   insert into source_private.events(packet_id,actor,action,revision) values(r.id,a,op,r.revision);
  end loop;
  return '{"invalidated":true}'::jsonb;
 end if;
 if op in ('read','check','save_draft') then
  select * into s from source_private.packets where id=(b->>'id')::uuid or case_id=(b->>'case_id')::uuid or draft->>'id'=b->>'draft_id' for update;
  if s.id is null then raise insufficient_privilege; end if;
  perform id from family_private.profiles where id=s.profile for share;
  perform id from memory_private.profiles where id=s.memory_profile for share;
 end if;
 return source_private.base_dispatch_e1(p);
end $$;
grant execute on function source_private.dispatch(jsonb) to ezcare_source_runtime;
reset role;
