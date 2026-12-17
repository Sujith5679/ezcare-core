-- Isolated synthetic development database only. No live action adapter or app/Auth changes.
do $$ begin if current_database()<>'ezcare_clinical_synthetic' then raise exception 'Isolated database required'; end if; end $$;
create role ezcare_appointment_owner nologin noinherit nobypassrls;
create role ezcare_appointment_runtime nologin noinherit nobypassrls;
create schema appointment_private authorization ezcare_appointment_owner;
revoke all on schema appointment_private from public;
set local role ezcare_appointment_owner;
alter default privileges in schema appointment_private revoke execute on functions from public;

create function appointment_private.ctx() returns jsonb language sql stable set search_path=pg_catalog as $$
 select nullif(current_setting('ezcare.appointment_context',true),'')::jsonb;
$$;
create function appointment_private.actor() returns uuid language sql stable set search_path=pg_catalog as $$
 select case when c->>'role'='patient' and c->>'aal' in ('aal1','aal2')
 and (c->>'expires')::bigint>extract(epoch from clock_timestamp())
 and (c->>'session')::uuid is not null and (c->>'profile')::uuid is not null then (c->>'actor')::uuid end
 from (select appointment_private.ctx() c) s;
$$;
create function appointment_private.own(a uuid,p uuid,s uuid) returns boolean language sql stable set search_path=pg_catalog as $$
 select a=appointment_private.actor() and p=(appointment_private.ctx()->>'profile')::uuid and s=(appointment_private.ctx()->>'session')::uuid;
$$;
create table appointment_private.scopes(
 actor uuid not null, profile uuid not null, session uuid not null,
 revision int not null default 0, granted boolean not null default false,
 primary key(actor,profile,session)
);
create function appointment_private.consented(a uuid,p uuid,s uuid,e int) returns boolean language sql stable set search_path=pg_catalog as $$
 select appointment_private.own(a,p,s) and exists(select 1 from appointment_private.scopes c
 where c.actor=a and c.profile=p and c.session=s and c.granted and c.revision=e);
$$;
create table appointment_private.appointments(
 id uuid primary key, actor uuid not null, profile uuid not null, session uuid not null, epoch int not null,
 revision int not null default 1, provider_id text not null check(provider_id in ('fixture:hospital_a','fixture:hospital_b','fixture:clinic','fixture:doctor_a','fixture:doctor_b')),
 provider_name text not null check(provider_name like 'SYNTHETIC %'), provider_kind text not null check(provider_kind in ('hospital','clinic','doctor')),
 slot timestamptz not null, state text not null check(state in ('booked','cancelled','rescheduled')),
 updated_at timestamptz not null default clock_timestamp()
);
create table appointment_private.proposals(
 id uuid primary key, actor uuid not null, profile uuid not null, session uuid not null, epoch int not null,
 action text not null check(action in ('book','reschedule','cancel')), state text not null default 'proposed'
 check(state in ('proposed','confirmed_by_user','executing','booked','failed','unknown','cancelled','rescheduled')),
 details jsonb not null, details_sha256 text not null, expires_at bigint not null,
 reason text, receipt text check(receipt in ('success','failure')), outcome text not null check(outcome in ('success','failure','delayed')),
 created_at timestamptz not null default clock_timestamp()
);
create table appointment_private.reservations(
 provider_id text not null, slot timestamptz not null, appointment_id uuid not null,
 actor uuid not null, profile uuid not null, session uuid not null, epoch int not null, expires bigint not null,
 primary key(provider_id,slot)
);
create table appointment_private.events(
 id bigint generated always as identity primary key, actor uuid not null, profile uuid not null, session uuid not null,
 epoch int not null, proposal_id uuid, state text not null, details_sha256 text,
 recorded_at timestamptz not null default clock_timestamp()
);
create table appointment_private.operations(
 actor uuid not null, profile uuid not null, session uuid not null, operation_id uuid not null,
 fingerprint text not null, epoch int not null, primary key(actor,profile,session,operation_id)
);
do $$ declare t text; begin
 foreach t in array array['scopes','appointments','proposals','reservations','events','operations'] loop
  execute format('alter table appointment_private.%I enable row level security',t);
  execute format('alter table appointment_private.%I force row level security',t);
  execute format('create policy own_scope on appointment_private.%I to ezcare_appointment_runtime using(appointment_private.own(actor,profile,session)) with check(appointment_private.own(actor,profile,session))',t);
 end loop;
 foreach t in array array['appointments','proposals','events'] loop
  execute format('create policy current_consent on appointment_private.%I as restrictive to ezcare_appointment_runtime using(appointment_private.consented(actor,profile,session,epoch)) with check(appointment_private.consented(actor,profile,session,epoch))',t);
 end loop;
end $$;
-- Cleanup can remove expired holds only; it cannot return another profile's data.
create policy expired_cleanup on appointment_private.reservations to ezcare_appointment_owner
 using(expires<=extract(epoch from clock_timestamp()));
create function appointment_private.expire_holds() returns void language sql security definer set search_path=pg_catalog as $$
 delete from appointment_private.reservations where expires<=extract(epoch from clock_timestamp());
$$;

create function appointment_private.dispatch(p jsonb) returns jsonb language plpgsql security invoker
set search_path=pg_catalog,appointment_private as $$
declare
 a uuid:=appointment_private.actor(); pid uuid:=(appointment_private.ctx()->>'profile')::uuid;
 sid uuid:=(appointment_private.ctx()->>'session')::uuid; op text:=p->>'action'; b jsonb:=p->'body';
 c appointment_private.scopes; q appointment_private.proposals; ap appointment_private.appointments;
 prior appointment_private.operations; oid uuid:=(b->>'operation_id')::uuid;
 fp text:=encode(sha256(convert_to(p::text,'UTF8')),'hex'); d jsonb; slot_at timestamptz;
 aid uuid; st text; has_conflict boolean:=false;
begin
 if a is null or pid is null then raise insufficient_privilege; end if;
 -- One bounded development scheduler serializes slot checks, consent and transitions.
 perform pg_advisory_xact_lock(5252);
 perform appointment_private.expire_holds();
 select * into c from appointment_private.scopes where actor=a and profile=pid and session=sid for update;
 if op='consent' then
  if b->>'confirmed' is distinct from 'true' or b->>'synthetic' is distinct from 'true' or oid is null then raise check_violation; end if;
  if c.actor is null then
   insert into appointment_private.scopes(actor,profile,session) values(a,pid,sid) returning * into c;
  end if;
 else
  if op<>'state' and (not coalesce(c.granted,false) or c.revision is distinct from (b->>'consent_revision')::int) then raise insufficient_privilege; end if;
 end if;
 if oid is not null then
  select * into prior from appointment_private.operations where actor=a and profile=pid and session=sid and operation_id=oid;
  if prior.actor is not null then
   if prior.fingerprint<>fp or prior.epoch<>c.revision then raise serialization_failure; end if;
   op:='state'; -- Read current state; never repeat a side effect.
  end if;
 end if;
 if op='consent' then
  if c.revision is distinct from (b->>'expected_revision')::int then raise serialization_failure; end if;
  if c.granted=(b->>'granted')::boolean then raise serialization_failure; end if;
  if c.granted then
   -- Erase consented appointment bodies; reserve no slot after revocation/regrant.
   delete from appointment_private.reservations where actor=a and profile=pid and session=sid;
   delete from appointment_private.proposals where actor=a and profile=pid and session=sid;
   delete from appointment_private.appointments where actor=a and profile=pid and session=sid;
   delete from appointment_private.events where actor=a and profile=pid and session=sid;
  end if;
  update appointment_private.scopes set revision=revision+1,granted=(b->>'granted')::boolean
   where actor=a and profile=pid and session=sid returning * into c;
 elsif op='propose' then
  if oid is null or b->>'canonical_details' is null then raise check_violation; end if;
  d:=(b->>'canonical_details')::jsonb;
  if encode(sha256(convert_to(b->>'canonical_details','UTF8')),'hex') is distinct from b->>'details_sha256'
  or d->>'profile_id'<>pid::text or (d->>'consent_revision')::int<>c.revision
  or d->>'label'<>'SIMULATED — NOT A REAL APPOINTMENT.' or d->>'provider_id' not in ('fixture:hospital_a','fixture:hospital_b','fixture:clinic','fixture:doctor_a','fixture:doctor_b')
  or d->>'provider_name' not like 'SYNTHETIC %' or (b->>'expires_at')::bigint<=extract(epoch from clock_timestamp())
  or (b->>'expires_at')::bigint>extract(epoch from clock_timestamp())+301
  or b->>'outcome' not in ('success','failure','delayed') then raise check_violation; end if;
  if (select count(*) from appointment_private.proposals)>=32 then raise check_violation; end if;
  if d->>'action'<>'book' then
   select * into ap from appointment_private.appointments where id=(d->>'appointment_id')::uuid for update;
   if ap.id is null or ap.revision<>(d->>'expected_revision')::int or ap.state not in ('booked','rescheduled')
   or ap.provider_id<>d->>'provider_id' then raise serialization_failure; end if;
  end if;
  if d->>'action'<>'cancel' then
   slot_at:=(d->>'slot')::timestamptz;
   if slot_at<=clock_timestamp() or slot_at>clock_timestamp()+interval '15 days'
   or extract(hour from slot_at at time zone 'Asia/Kolkata') not in (10,14)
   or extract(minute from slot_at at time zone 'Asia/Kolkata')<>0 or extract(second from slot_at)<>0 then raise check_violation; end if;
  end if;
  insert into appointment_private.proposals(id,actor,profile,session,epoch,action,details,details_sha256,expires_at,outcome)
   values(oid,a,pid,sid,c.revision,d->>'action',d,b->>'details_sha256',(b->>'expires_at')::bigint,b->>'outcome') returning * into q;
  insert into appointment_private.events(actor,profile,session,epoch,proposal_id,state,details_sha256)
   values(a,pid,sid,c.revision,q.id,'proposed',q.details_sha256);
 elsif op in ('confirm','reconcile') then
  select * into q from appointment_private.proposals where id=(b->>'proposal_id')::uuid for update;
  if q.id is null or b->>'confirmed' is distinct from 'true' then raise insufficient_privilege; end if;
  d:=q.details; aid:=(d->>'appointment_id')::uuid;
  if op='confirm' then
   if oid is null or q.state<>'proposed' or q.details_sha256 is distinct from b->>'details_sha256'
   or q.expires_at<=extract(epoch from clock_timestamp()) then raise serialization_failure; end if;
   if q.action<>'book' then
    select * into ap from appointment_private.appointments where id=aid for update;
    if ap.id is null or ap.state not in ('booked','rescheduled') or ap.slot<=clock_timestamp()
    or ap.revision<>(d->>'expected_revision')::int then raise serialization_failure; end if;
   end if;
   if exists(select 1 from appointment_private.proposals where id<>q.id and state='unknown' and details->>'appointment_id'=aid::text) then raise serialization_failure; end if;
   if q.action<>'cancel' and (d->>'slot')::timestamptz<=clock_timestamp() then raise serialization_failure; end if;
   insert into appointment_private.events(actor,profile,session,epoch,proposal_id,state,details_sha256)
    values(a,pid,sid,c.revision,q.id,'confirmed_by_user',q.details_sha256), (a,pid,sid,c.revision,q.id,'executing',q.details_sha256);
   if q.action<>'cancel' then
    -- UNIQUE(provider,slot) also protects against concurrent other-profile requests.
    begin
     if q.action='reschedule' and ap.slot=(d->>'slot')::timestamptz then raise unique_violation; end if;
     insert into appointment_private.reservations values(d->>'provider_id',(d->>'slot')::timestamptz,aid,a,pid,sid,c.revision,(appointment_private.ctx()->>'expires')::bigint);
    exception when unique_violation then has_conflict:=true; end;
   end if;
   update appointment_private.proposals set receipt=case when has_conflict or outcome='failure' then 'failure' else 'success' end,
    reason=case when has_conflict then 'Fictional slot is already reserved.' when outcome='failure' then 'Fictional adapter declined; no action applied.' else null end,
    state=case when outcome='delayed' and not has_conflict then 'unknown' else 'executing' end where id=q.id returning * into q;
   if q.state='unknown' then
    insert into appointment_private.events(actor,profile,session,epoch,proposal_id,state,details_sha256) values(a,pid,sid,c.revision,q.id,'unknown',q.details_sha256);
   end if;
  elsif q.state not in ('unknown','booked','rescheduled','cancelled','failed') then raise serialization_failure;
  end if;
  if (op='confirm' and q.state<>'unknown') or (op='reconcile' and q.state='unknown') then
   -- Reconciliation consults the durable sandbox receipt, never executes the adapter again.
   if q.receipt='failure' then
    if q.action<>'cancel' and q.reason is distinct from 'Fictional slot is already reserved.' then delete from appointment_private.reservations where appointment_id=aid and slot=(d->>'slot')::timestamptz; end if;
    st:='failed';
   elsif q.receipt='success' then
    if q.action='book' then
     insert into appointment_private.appointments(id,actor,profile,session,epoch,provider_id,provider_name,provider_kind,slot,state)
      values(aid,a,pid,sid,c.revision,d->>'provider_id',d->>'provider_name',d->>'provider_kind',(d->>'slot')::timestamptz,'booked'); st:='booked';
    else
     select * into ap from appointment_private.appointments where id=aid for update;
     if ap.id is null or ap.revision<>(d->>'expected_revision')::int then raise serialization_failure; end if;
     delete from appointment_private.reservations where appointment_id=aid and slot=ap.slot;
     st:=case when q.action='cancel' then 'cancelled' else 'rescheduled' end;
     update appointment_private.appointments set slot=case when q.action='reschedule' then (d->>'slot')::timestamptz else slot end,
      state=st,revision=revision+1,updated_at=clock_timestamp() where id=aid;
    end if;
   else raise serialization_failure; end if;
   update appointment_private.proposals set state=st where id=q.id returning * into q;
   insert into appointment_private.events(actor,profile,session,epoch,proposal_id,state,details_sha256) values(a,pid,sid,c.revision,q.id,st,q.details_sha256);
  end if;
 elsif op<>'state' then raise insufficient_privilege;
 end if;
 if oid is not null and prior.actor is null then
  insert into appointment_private.operations values(a,pid,sid,oid,fp,c.revision);
 end if;
 return jsonb_build_object('consent_revision',coalesce(c.revision,0),'consented',coalesce(c.granted,false),
 'appointments',coalesce((select jsonb_agg(jsonb_build_object('id',id,'revision',revision,'provider_id',provider_id,'provider_name',provider_name,
 'provider_kind',provider_kind,'slot',to_char(slot at time zone 'UTC','YYYY-MM-DD"T"HH24:MI:SS"Z"'),'state',state,'updated_at',updated_at) order by slot) from appointment_private.appointments),'[]'),
 'proposals',coalesce((select jsonb_agg(jsonb_build_object('id',id,'action',action,'state',state,'details',details,'details_sha256',details_sha256,'expires_at',expires_at,'reason',reason) order by created_at desc) from appointment_private.proposals),'[]'));
end $$;
grant usage on schema appointment_private to ezcare_appointment_runtime;
grant execute on all functions in schema appointment_private to ezcare_appointment_runtime;
grant select,insert,update,delete on all tables in schema appointment_private to ezcare_appointment_runtime;
grant usage on all sequences in schema appointment_private to ezcare_appointment_runtime;
-- Events/proposals are revisioned through dispatch; callers have no SQL connection.
reset role;
