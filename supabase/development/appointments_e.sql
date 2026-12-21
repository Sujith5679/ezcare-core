-- Explicit same-owner/profile reauthorization, never automatic session revival.
do $$ begin if current_database()<>'ezcare_clinical_synthetic' then raise exception 'Isolated database required'; end if; end $$;
set local role ezcare_family_owner;
grant usage on schema family_private to ezcare_appointment_owner;
grant execute on function family_private.lock_memory_scope() to ezcare_appointment_owner;
reset role;
set local role ezcare_appointment_owner;
alter default privileges in schema appointment_private revoke execute on functions from public;
-- Only the definer below can inspect an owner's old consented sessions. The
-- request runtime's original exact-session RLS remains unchanged.
create policy resume_owner on appointment_private.scopes to ezcare_appointment_owner
 using(actor=appointment_private.actor() and profile=(appointment_private.ctx()->>'profile')::uuid)
 with check(actor=appointment_private.actor() and profile=(appointment_private.ctx()->>'profile')::uuid);
create policy resume_owner on appointment_private.appointments to ezcare_appointment_owner
 using(actor=appointment_private.actor() and profile=(appointment_private.ctx()->>'profile')::uuid)
 with check(actor=appointment_private.actor() and profile=(appointment_private.ctx()->>'profile')::uuid);
create policy resume_owner on appointment_private.proposals for select to ezcare_appointment_owner
 using(actor=appointment_private.actor() and profile=(appointment_private.ctx()->>'profile')::uuid);
create policy resume_owner on appointment_private.reservations to ezcare_appointment_owner
 using(actor=appointment_private.actor() and profile=(appointment_private.ctx()->>'profile')::uuid)
 with check(actor=appointment_private.actor() and profile=(appointment_private.ctx()->>'profile')::uuid);
create policy resume_owner on appointment_private.operations to ezcare_appointment_owner
 using(actor=appointment_private.actor() and profile=(appointment_private.ctx()->>'profile')::uuid and session=(appointment_private.ctx()->>'session')::uuid)
 with check(actor=appointment_private.actor() and profile=(appointment_private.ctx()->>'profile')::uuid and session=(appointment_private.ctx()->>'session')::uuid);
create policy resume_owner on appointment_private.events for insert to ezcare_appointment_owner
 with check(actor=appointment_private.actor() and profile=(appointment_private.ctx()->>'profile')::uuid and session=(appointment_private.ctx()->>'session')::uuid);

create function appointment_private.resume(p jsonb) returns jsonb language plpgsql security definer set search_path=pg_catalog as $$
declare
 a uuid:=appointment_private.actor(); pid uuid:=(appointment_private.ctx()->>'profile')::uuid;
 sid uuid:=(appointment_private.ctx()->>'session')::uuid; b jsonb:=p->'body'; op text:=p->>'action';
 c appointment_private.scopes; prior appointment_private.operations; rows jsonb; sha text;
 old_count int; blocked boolean; oid uuid:=(b->>'operation_id')::uuid;
 fp text:=encode(sha256(convert_to(p::text,'UTF8')),'hex');
begin
 if a is null or pid is null or op not in ('resume_preview','resume_confirm') then raise insufficient_privilege; end if;
 perform set_config('ezcare.family_context',(appointment_private.ctx() || jsonb_build_object('family_revision',appointment_private.ctx()->'scope_revision'))::text,true);
 perform family_private.lock_memory_scope();
 perform pg_advisory_xact_lock(5252);
 perform appointment_private.expire_holds();
 select * into c from appointment_private.scopes where actor=a and profile=pid and session=sid for update;
 if oid is not null then
  select * into prior from appointment_private.operations where actor=a and profile=pid and session=sid and operation_id=oid;
  if prior.actor is not null then
   if prior.fingerprint<>fp or prior.epoch is distinct from c.revision then raise serialization_failure; end if;
   return jsonb_build_object('restored',true);
  end if;
 end if;
 -- Include the current scope in the snapshot to fence concurrent changes.
 select coalesce(jsonb_agg(to_jsonb(ap) order by ap.id),'[]') into rows
 from appointment_private.appointments ap join appointment_private.scopes sc
 on(sc.actor,sc.profile,sc.session,sc.revision)=(ap.actor,ap.profile,ap.session,ap.epoch)
 where ap.actor=a and ap.profile=pid and sc.granted;
 if jsonb_array_length(rows)>32 then raise check_violation; end if;
 select count(*) into old_count from jsonb_array_elements(rows) r where r->>'session'<>sid::text;
 select exists(select 1 from appointment_private.proposals q join appointment_private.scopes sc
 on(sc.actor,sc.profile,sc.session,sc.revision)=(q.actor,q.profile,q.session,q.epoch)
 where q.actor=a and q.profile=pid and sc.granted and q.state in ('unknown','executing','confirmed_by_user')) into blocked;
 sha:=encode(sha256(convert_to(jsonb_build_object('records',rows,'current_consent',coalesce(c.revision,0),
 'family_revision',appointment_private.ctx()->'scope_revision','blocked',blocked)::text,'UTF8')),'hex');
 if op='resume_preview' then
  return jsonb_build_object('profile_id',pid,'count',old_count,'snapshot_sha256',sha,'blocked',blocked);
 end if;
 if oid is null or b->>'confirmed' is distinct from 'true' or b->>'snapshot_sha256' is distinct from sha
 or blocked or old_count=0 then raise serialization_failure; end if;
 -- Fail if a previously expired hold now belongs to a different booking. Never
 -- claim restored availability or silently overwrite somebody else's slot.
 if exists(select 1 from jsonb_array_elements(rows) r join appointment_private.reservations h
 on h.provider_id=r->>'provider_id' and h.slot=(r->>'slot')::timestamptz
 where r->>'state' in ('booked','rescheduled') and (r->>'slot')::timestamptz>clock_timestamp()
 and h.appointment_id<>(r->>'id')::uuid and h.expires>extract(epoch from clock_timestamp())) then raise serialization_failure; end if;
 insert into appointment_private.scopes(actor,profile,session,revision,granted) values(a,pid,sid,1,true)
 on conflict(actor,profile,session) do update set revision=scopes.revision+1,granted=true returning * into c;
 -- Every restored record gets a fresh revision; old confirmations/monitoring
 -- targets cannot authorize a mutation or continue a schedule.
 update appointment_private.appointments ap set session=sid,epoch=c.revision,revision=revision+1,updated_at=clock_timestamp()
 where ap.id in(select (r->>'id')::uuid from jsonb_array_elements(rows) r);
 update appointment_private.reservations h set session=sid,epoch=c.revision
 where h.appointment_id in(select (r->>'id')::uuid from jsonb_array_elements(rows) r);
 -- UNIQUE indexes, not an owner-filtered read, settle cross-owner conflicts.
 -- A conflicting hidden hold must abort the whole resumption transaction.
 insert into appointment_private.reservations(provider_id,slot,appointment_id,actor,profile,session,epoch,expires)
 select ap.provider_id,ap.slot,ap.id,a,pid,sid,c.revision,extract(epoch from ap.slot+interval '30 minutes')::bigint
 from appointment_private.appointments ap where ap.actor=a and ap.profile=pid and ap.session=sid
 and ap.epoch=c.revision and ap.state in ('booked','rescheduled') and ap.slot>clock_timestamp()
 on conflict(provider_id,slot) do update set session=excluded.session,epoch=excluded.epoch,expires=excluded.expires
 where reservations.appointment_id=excluded.appointment_id;
 if exists(select 1 from appointment_private.appointments ap where ap.actor=a and ap.profile=pid and ap.session=sid
 and ap.epoch=c.revision and ap.state in ('booked','rescheduled') and ap.slot>clock_timestamp()
 and not exists(select 1 from appointment_private.reservations h where h.appointment_id=ap.id and h.slot=ap.slot)) then raise serialization_failure; end if;
 update appointment_private.scopes set granted=false,revision=revision+1
 where actor=a and profile=pid and session<>sid and granted;
 insert into appointment_private.events(actor,profile,session,epoch,state,details_sha256)
 values(a,pid,sid,c.revision,'explicit_session_resumption',sha);
 insert into appointment_private.operations values(a,pid,sid,oid,fp,c.revision);
 return jsonb_build_object('restored',true);
end $$;
grant execute on function appointment_private.resume(jsonb) to ezcare_appointment_runtime;
reset role;
