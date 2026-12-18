-- Isolated synthetic family authorization only. No real identities or contact channels.
do $$ begin if current_database()<>'ezcare_clinical_synthetic' then raise exception 'Isolated database required'; end if; end $$;
create role ezcare_family_owner nologin noinherit nobypassrls;
create role ezcare_family_runtime nologin noinherit nobypassrls;
create schema family_private authorization ezcare_family_owner;
revoke all on schema family_private from public;
set local role ezcare_family_owner;
alter default privileges in schema family_private revoke execute on functions from public;
create function family_private.ctx() returns jsonb language sql stable set search_path=pg_catalog as $$ select nullif(current_setting('ezcare.family_context',true),'')::jsonb $$;
create function family_private.actor() returns uuid language sql stable set search_path=pg_catalog as $$
 select case when (c->>'expires')::bigint>extract(epoch from clock_timestamp()) and (c->>'session')::uuid is not null
 and ((c->>'role' in ('patient','caregiver') and c->>'aal' in ('aal1','aal2')) or (c->>'role' in ('doctor','admin') and c->>'aal'='aal2')) then (c->>'actor')::uuid end from(select family_private.ctx() c)s;
$$;
create table family_private.sessions(actor uuid not null,session uuid not null,role text not null,expires bigint not null,active boolean not null default true,primary key(actor,session));
create table family_private.profiles(id uuid primary key,owner uuid not null,owner_session uuid not null,label text not null check(label ~ '^SYNTHETIC [A-Za-z0-9 _.\-]{1,60}$'),kind text not null check(kind in ('self','dependent')),consented boolean not null default false,revision int not null default 0);
create table family_private.selections(actor uuid not null,session uuid not null,profile_id uuid references family_private.profiles,revision int not null default 0,context uuid not null default gen_random_uuid(),primary key(actor,session));
create table family_private.grants(id uuid primary key,profile_id uuid not null references family_private.profiles,owner uuid not null,owner_session uuid not null,caregiver uuid not null,caregiver_session uuid not null,scopes jsonb not null,epoch int not null,revision int not null default 1,active boolean not null default true,basis text not null check(basis in ('owner_consent','simulated_verified_guardian')),expires bigint not null);
create table family_private.guardians(id uuid primary key,profile_id uuid not null references family_private.profiles,caregiver uuid not null,caregiver_session uuid not null,scopes jsonb not null,state text not null default 'pending' check(state in ('pending','simulated_verified','rejected')),revision int not null default 1,verified_by uuid);
create table family_private.contacts(id uuid primary key,profile_id uuid not null references family_private.profiles,owner uuid not null,owner_session uuid not null,recipient uuid not null,label text not null check(label ~ '^SYNTHETIC [A-Za-z0-9 _.\-]{1,60}$'),opted_in boolean not null,in_app boolean not null,revision int not null default 1,unique(profile_id,recipient));
create table family_private.records(id uuid primary key,profile_id uuid not null references family_private.profiles,owner uuid not null,session uuid not null,epoch int not null,wording text not null check(wording like 'SYNTHETIC %' and length(wording)<=250),origin text not null default 'patient_reported' check(origin='patient_reported'),verification text not null default 'unverified' check(verification='unverified'),recorded_at timestamptz not null default clock_timestamp());
create table family_private.notifications(id uuid primary key default gen_random_uuid(),profile_id uuid not null references family_private.profiles,contact_id uuid not null references family_private.contacts,operation_id uuid not null,actor uuid not null,session uuid not null,recipient uuid not null,epoch int not null,label text not null default 'SIMULATED EMERGENCY CONTACT NOTIFICATION — NO EXTERNAL CONTACT OR DISPATCH.',recorded_at timestamptz not null default clock_timestamp(),unique(profile_id,contact_id,operation_id));
create table family_private.events(id bigint generated always as identity primary key,actor uuid not null,session uuid not null,profile_id uuid,action text not null,reference uuid,recorded_at timestamptz not null default clock_timestamp());
create table family_private.operations(actor uuid not null,session uuid not null,operation_id uuid not null,fingerprint text not null,primary key(actor,session,operation_id));
do $$ declare t text; begin foreach t in array array['sessions','profiles','selections','grants','guardians','contacts','records','notifications','events','operations'] loop
 execute format('alter table family_private.%I enable row level security',t); execute format('alter table family_private.%I force row level security',t);
 execute format('create policy private_owner on family_private.%I to ezcare_family_owner using(true) with check(true)',t);
end loop; end $$;
create function family_private.live(a uuid,s uuid) returns boolean language sql stable security definer set search_path=pg_catalog as $$
 select exists(select 1 from family_private.sessions where actor=a and session=s and active and expires>extract(epoch from clock_timestamp()));
$$;
create function family_private.valid_scopes(s jsonb) returns boolean language sql immutable set search_path=pg_catalog as $$
 select jsonb_typeof(s)='array' and jsonb_array_length(s) between 1 and 5 and '["appointments.read","followups.read","checkins.write","emergency.notify","contacts.inbox"]'::jsonb @> s and (not s ? 'checkins.write' or s ? 'followups.read');
$$;
create function family_private.allowed(pid uuid,scope text) returns boolean language sql stable security definer set search_path=pg_catalog as $$
 select family_private.live(family_private.actor(),(family_private.ctx()->>'session')::uuid) and exists(select 1 from family_private.selections sel join family_private.profiles p on p.id=sel.profile_id
 where p.id=pid and p.consented and sel.actor=family_private.actor() and sel.session=(family_private.ctx()->>'session')::uuid
 and ((p.owner=sel.actor and family_private.ctx()->>'role'='patient') or (family_private.ctx()->>'role'='caregiver' and exists(
 select 1 from family_private.grants g where g.profile_id=p.id and g.caregiver=sel.actor and g.caregiver_session=sel.session and g.active and g.epoch=p.revision and g.scopes ? scope and g.expires>extract(epoch from clock_timestamp()) and family_private.live(g.owner,g.owner_session)))));
$$;
create function family_private.profile_open(owner_id uuid,pid uuid) returns boolean language sql stable security definer set search_path=pg_catalog as $$
 select not exists(select 1 from family_private.profiles where id=pid and owner=owner_id) or exists(select 1 from family_private.profiles where id=pid and owner=owner_id and consented);
$$;
create function family_private.visible_profile(pid uuid) returns boolean language sql stable security definer set search_path=pg_catalog as $$
 select family_private.live(family_private.actor(),(family_private.ctx()->>'session')::uuid) and exists(select 1 from family_private.profiles p where p.id=pid and ((p.owner=family_private.actor() and family_private.ctx()->>'role'='patient') or exists(select 1 from family_private.grants g where g.profile_id=p.id and g.caregiver=family_private.actor() and g.caregiver_session=(family_private.ctx()->>'session')::uuid and g.active and g.epoch=p.revision and p.consented and g.expires>extract(epoch from clock_timestamp()) and family_private.live(g.owner,g.owner_session))));
$$;
create policy own_selection on family_private.selections for select to ezcare_family_runtime using(actor=family_private.actor() and session=(family_private.ctx()->>'session')::uuid);
create policy visible_profiles on family_private.profiles for select to ezcare_family_runtime using(family_private.visible_profile(id));
create policy visible_grants on family_private.grants for select to ezcare_family_runtime using((owner=family_private.actor() and owner_session=(family_private.ctx()->>'session')::uuid) or (caregiver=family_private.actor() and caregiver_session=(family_private.ctx()->>'session')::uuid and active and family_private.visible_profile(profile_id)));
create policy own_records on family_private.records for select to ezcare_family_runtime using(owner=family_private.actor() and session=(family_private.ctx()->>'session')::uuid and family_private.allowed(profile_id,'records.read') and epoch=(select revision from family_private.profiles where id=profile_id));
create policy permitted_notifications on family_private.notifications for select to ezcare_family_runtime using(family_private.allowed(profile_id,'contacts.inbox') and (recipient=family_private.actor() or exists(select 1 from family_private.profiles p where p.id=profile_id and p.owner=family_private.actor())) and epoch=(select revision from family_private.profiles where id=profile_id) and exists(select 1 from family_private.contacts c where c.id=contact_id and c.opted_in and c.in_app));
reset role;

-- Source metadata only; no clinical draft bodies, assessments, evidence or raw memory facts.
grant usage on schema appointment_private,monitoring_private,care_private,memory_private to ezcare_family_owner;
grant select on appointment_private.appointments,appointment_private.scopes to ezcare_family_owner;
grant select on monitoring_private.jobs to ezcare_family_owner;
grant update(state,responded_at) on monitoring_private.jobs to ezcare_family_owner;
grant select(id,case_id,assignment_revision,patient_id,profile_id,patient_session,doctor_id,doctor_session,revision,state,consented,consent_revision,in_app_reminders,schedule,source_id,source_revision,source_sha256,auth_until,window_seconds,appointment_binding) on monitoring_private.plans to ezcare_family_owner;
grant select(id,patient_id,patient_profile,revision,state,consent,doctor_id,doctor_revision,verification_revision,source_profile,source_revision,source_epoch,access_expires,patient_expires,consent_revision) on care_private.cases to ezcare_family_owner;
grant select(id,revision,consent,consent_epoch) on memory_private.profiles to ezcare_family_owner;
grant select(id,revision,data) on care_private.doctors to ezcare_family_owner;
grant select(doctor_id,revision,status) on care_private.verifications to ezcare_family_owner;
grant select(case_id,assignment_revision,sequence,review_state,emergency) on care_private.review_heads to ezcare_family_owner;
grant select(id,case_id,assignment_revision,revision,state,artifact_sha256,approval_sequence) on care_private.delivery_heads to ezcare_family_owner;
-- A family consent withdrawal invalidates prior clinical approvals and native
-- appointment consent epochs. Regranting family access cannot revive them.
grant update(state,revision,consent,consent_revision) on care_private.cases to ezcare_family_owner;
grant update(granted,revision) on appointment_private.scopes to ezcare_family_owner;
create policy family_revoke_case on care_private.cases for update to ezcare_family_owner
 using(family_private.ctx()->>'role'='patient' and patient_id=family_private.actor() and family_private.allowed(patient_profile,'followups.read'))
 with check(family_private.ctx()->>'role'='patient' and patient_id=family_private.actor() and state='invalidated' and not consent);
create policy family_revoke_appointment_scope on appointment_private.scopes for update to ezcare_family_owner
 using(family_private.ctx()->>'role'='patient' and actor=family_private.actor() and family_private.allowed(profile,'appointments.read'))
 with check(family_private.ctx()->>'role'='patient' and actor=family_private.actor() and not granted);
create policy family_appointment_scope on appointment_private.appointments for select to ezcare_family_owner using(family_private.allowed(profile,'appointments.read'));
create policy family_appointment_consent on appointment_private.scopes for select to ezcare_family_owner using(family_private.allowed(profile,'appointments.read'));
create policy family_plan_scope on monitoring_private.plans for select to ezcare_family_owner using(family_private.allowed(profile_id,'followups.read'));
create policy family_appointment_source on appointment_private.appointments for select to ezcare_family_owner using(family_private.allowed(profile,'followups.read') and exists(select 1 from monitoring_private.plans p where p.profile_id=profile and p.appointment_binding->'appointment'->>'id'=appointments.id::text));
create policy family_appointment_source_consent on appointment_private.scopes for select to ezcare_family_owner using(family_private.allowed(profile,'followups.read'));
create policy family_job_read on monitoring_private.jobs for select to ezcare_family_owner using(exists(select 1 from monitoring_private.plans p where p.id=plan_id));
create policy family_job_write on monitoring_private.jobs for update to ezcare_family_owner using(exists(select 1 from monitoring_private.plans p where p.id=plan_id and family_private.allowed(p.profile_id,'checkins.write'))) with check(exists(select 1 from monitoring_private.plans p where p.id=plan_id and family_private.allowed(p.profile_id,'checkins.write')));
create policy family_case_metadata on care_private.cases for select to ezcare_family_owner using(family_private.allowed(patient_profile,'followups.read'));
create policy family_source_metadata on memory_private.profiles for select to ezcare_family_owner using(exists(select 1 from care_private.cases c where c.source_profile=profiles.id));
create policy family_doctor_metadata on care_private.doctors for select to ezcare_family_owner using(family_private.actor() is not null);
create policy family_verification_metadata on care_private.verifications for select to ezcare_family_owner using(family_private.actor() is not null);
create policy family_review_metadata on care_private.review_heads for select to ezcare_family_owner using(exists(select 1 from care_private.cases c where c.id=case_id));
create policy family_delivery_metadata on care_private.delivery_heads for select to ezcare_family_owner using(exists(select 1 from care_private.cases c where c.id=case_id));
alter table monitoring_private.observations drop constraint observations_origin_check;
alter table monitoring_private.observations add constraint observations_origin_check check(origin in ('patient_reported','caregiver_reported'));
alter table monitoring_private.observations add column reporter_id uuid;
alter table monitoring_private.observations add column grant_id uuid;
alter table monitoring_private.observations add column grant_revision int;
grant insert on monitoring_private.observations to ezcare_family_owner;
create policy caregiver_observation_insert on monitoring_private.observations for insert to ezcare_family_owner with check(origin='caregiver_reported' and verification='unverified' and reporter_id=family_private.actor() and family_private.allowed(profile_id,'checkins.write'));

grant usage on schema family_private to ezcare_care_runtime,ezcare_care_owner;
grant execute on function family_private.profile_open to ezcare_care_runtime,ezcare_care_owner;
create policy family_profile_consent on care_private.cases as restrictive to ezcare_care_runtime,ezcare_care_owner using(family_private.profile_open(patient_id,patient_profile)) with check(family_private.profile_open(patient_id,patient_profile));
create policy family_active_case on care_private.cases as restrictive to ezcare_care_runtime,ezcare_care_owner
 using(care_private.kind()<>'patient' or nullif(care_private.ctx()->>'profile','') is null or patient_profile=(care_private.ctx()->>'profile')::uuid)
 with check(care_private.kind()<>'patient' or nullif(care_private.ctx()->>'profile','') is null or patient_profile=(care_private.ctx()->>'profile')::uuid);

set local role ezcare_family_owner;
create function family_private.clinical_open(pid uuid,mid uuid) returns boolean language sql stable security definer set search_path=pg_catalog as $$
 select family_private.allowed(pid,'followups.read') and exists(
 select 1 from monitoring_private.plans p join care_private.cases c on c.id=p.case_id
 join memory_private.profiles src on src.id=c.source_profile join care_private.doctors doc on doc.id=c.doctor_id
 join care_private.verifications ver on ver.doctor_id=doc.id join care_private.review_heads h on h.case_id=c.id and h.assignment_revision=c.revision
 join care_private.delivery_heads d on d.id=p.source_id
 where p.id=mid and p.profile_id=pid and p.consented and p.auth_until>extract(epoch from clock_timestamp()) and p.state<>'cancelled'
 and c.state='assigned' and c.consent and c.revision=p.assignment_revision and c.patient_profile=p.profile_id and c.patient_id=p.patient_id
 and c.access_expires>clock_timestamp() and c.patient_expires>clock_timestamp()
 and src.consent and src.revision=c.source_revision and src.consent_epoch=c.source_epoch
 and doc.revision=c.doctor_revision and ver.revision=c.verification_revision and ver.status='simulated_verified'
 and (doc.data->>'available_from')::timestamptz<=clock_timestamp() and (doc.data->>'available_until')::timestamptz>clock_timestamp()
 and h.review_state='simulated_approved' and not h.emergency and d.case_id=c.id and d.assignment_revision=c.revision
 and d.revision=p.source_revision and d.artifact_sha256=p.source_sha256 and d.state in ('released','acknowledged') and d.approval_sequence=h.sequence
 and family_private.live(p.patient_id,p.patient_session) and exists(select 1 from family_private.selections sel where sel.actor=p.patient_id and sel.session=p.patient_session and sel.profile_id=pid)
 and (p.appointment_binding is null or p.appointment_binding='null'::jsonb or exists(
 select 1 from appointment_private.appointments ap join appointment_private.scopes sc on sc.actor=ap.actor and sc.profile=ap.profile and sc.session=ap.session
 where ap.id=(p.appointment_binding->'appointment'->>'id')::uuid and ap.profile=pid and ap.actor=p.patient_id and ap.session=p.patient_session
 and ap.revision=(p.appointment_binding->'appointment'->>'revision')::int and ap.state in ('booked','rescheduled') and ap.slot>clock_timestamp()
 and sc.granted and sc.revision=(p.appointment_binding->>'consent_revision')::int and ap.epoch=sc.revision))
 );
$$;

create function family_private.dispatch(p jsonb) returns jsonb language plpgsql security definer set search_path=pg_catalog as $$
declare a uuid:=family_private.actor(); s uuid:=(family_private.ctx()->>'session')::uuid; k text:=family_private.ctx()->>'role';
 op text:=p->>'action'; b jsonb:=coalesce(p->'body','{}'); pid uuid:=coalesce((b->>'profile_id')::uuid,(family_private.ctx()->>'profile')::uuid);
 oid uuid:=(b->>'operation_id')::uuid; fp text:=encode(sha256(convert_to(p::text,'UTF8')),'hex');
 sel family_private.selections; prof family_private.profiles; chosen_grant family_private.grants; guardian family_private.guardians; rec family_private.operations;
 other family_private.sessions; stamp bigint:=extract(epoch from clock_timestamp())::bigint; mid uuid; job monitoring_private.jobs; plan monitoring_private.plans;
 appts jsonb:='[]'; plans jsonb:='[]'; result jsonb; oldop text:=op;
begin
 if a is null then raise insufficient_privilege; end if;
 perform pg_advisory_xact_lock(hashtextextended(a::text||s::text,631));
 if op='register' then
  insert into family_private.sessions(actor,session,role,expires) values(a,s,k,(family_private.ctx()->>'expires')::bigint)
   on conflict(actor,session) do update set role=excluded.role,expires=excluded.expires;
  if k='patient' then
   insert into family_private.profiles(id,owner,owner_session,label,kind) values((b->>'default_profile')::uuid,a,s,'SYNTHETIC Self','self') on conflict do nothing;
   if not exists(select 1 from family_private.profiles where id=(b->>'default_profile')::uuid and owner=a) then raise insufficient_privilege; end if;
  end if;
  insert into family_private.selections(actor,session,profile_id) values(a,s,case when k='patient' then (b->>'default_profile')::uuid else null end) on conflict do nothing;
 elsif not family_private.live(a,s) then raise insufficient_privilege; end if;
 select * into sel from family_private.selections where actor=a and session=s;
 if op='logout' then
  update family_private.sessions set active=false where actor=a and session=s;
  return '{}';
 end if;
 if op='select' then
  if b->>'confirmed' is distinct from 'true' or sel.revision<>(b->>'expected_revision')::int or not family_private.visible_profile(pid) then raise serialization_failure; end if;
  update family_private.selections set profile_id=pid,revision=revision+1,context=gen_random_uuid() where actor=a and session=s returning * into sel;
  insert into family_private.events(actor,session,profile_id,action) values(a,s,pid,'profile_selected');
 elsif op='create' then
  if k<>'patient' or b->>'synthetic' is distinct from 'true' or (select count(*) from family_private.profiles where owner=a)>=8 then raise insufficient_privilege; end if;
  insert into family_private.profiles(id,owner,owner_session,label,kind) values(oid,a,s,b->>'label',b->>'kind');
 elsif op='guardian_request' then
  if k<>'caregiver' or b->>'simulated_declaration' is distinct from 'true' or b->>'confirmed' is distinct from 'true' or not family_private.valid_scopes(b->'scopes')
   or not exists(select 1 from family_private.profiles where id=pid and kind='dependent') or (select count(*) from family_private.guardians where caregiver=a)>=8 then raise insufficient_privilege; end if;
  insert into family_private.guardians(id,profile_id,caregiver,caregiver_session,scopes) values(oid,pid,a,s,b->'scopes');
 elsif op='guardian_decide' then
  if k<>'admin' or family_private.ctx()->>'aal'<>'aal2' or b->>'simulated_only' is distinct from 'true' or b->>'confirmed' is distinct from 'true' then raise insufficient_privilege; end if;
  select * into guardian from family_private.guardians where id=(b->>'request_id')::uuid for update;
  if guardian.id is null or guardian.revision<>(b->>'expected_revision')::int or guardian.state<>'pending' then raise serialization_failure; end if;
  select * into prof from family_private.profiles where id=guardian.profile_id and kind='dependent' for update;
  if prof.id is null or not family_private.live(guardian.caregiver,guardian.caregiver_session) or not family_private.live(prof.owner,prof.owner_session) then raise insufficient_privilege; end if;
  update family_private.guardians set state=case when (b->>'verified')::boolean then 'simulated_verified' else 'rejected' end,revision=revision+1,verified_by=a where id=guardian.id;
  if (b->>'verified')::boolean then
   if not prof.consented then update family_private.profiles set consented=true,revision=revision+1 where id=prof.id returning * into prof; end if;
   insert into family_private.grants(id,profile_id,owner,owner_session,caregiver,caregiver_session,scopes,epoch,basis,expires)
    values(guardian.id,prof.id,prof.owner,prof.owner_session,guardian.caregiver,guardian.caregiver_session,guardian.scopes,prof.revision,'simulated_verified_guardian',least((select expires from family_private.sessions where actor=prof.owner and session=prof.owner_session),(select expires from family_private.sessions where actor=guardian.caregiver and session=guardian.caregiver_session)));
  end if;
  insert into family_private.events(actor,session,profile_id,action,reference) values(a,s,prof.id,'simulated_guardian_decision',guardian.id);
 elsif op not in ('register','state') then
  if pid is distinct from sel.profile_id then raise insufficient_privilege; end if;
  select * into prof from family_private.profiles where id=pid for update;
  if prof.id is null or not family_private.visible_profile(pid) then raise insufficient_privilege; end if;
  if oid is not null then
   select * into rec from family_private.operations where actor=a and session=s and operation_id=oid;
   if rec.actor is not null then
    if rec.fingerprint<>fp then raise serialization_failure; end if;
    op:='workspace';
   end if;
  end if;
  if op in ('consent','grant','revoke','contact','record') and (k<>'patient' or prof.owner<>a) then raise insufficient_privilege; end if;
  if op='consent' then
   if prof.revision<>(b->>'expected_revision')::int or b->>'confirmed' is distinct from 'true' then raise serialization_failure; end if;
   if b->>'granted'='false' then
    update care_private.cases set state='invalidated',consent=false,revision=revision+1,consent_revision=consent_revision+1 where patient_id=a and patient_profile=pid and state in ('offered','assigned');
    update appointment_private.scopes set granted=false,revision=revision+1 where actor=a and profile=pid and granted;
   end if;
   update family_private.profiles set consented=(b->>'granted')::boolean,owner_session=s,revision=revision+1 where id=pid returning * into prof;
   update family_private.grants set active=false,revision=revision+1 where profile_id=pid and active;
   update family_private.selections set profile_id=null,revision=revision+1,context=gen_random_uuid() where profile_id=pid and actor<>a;
   if not prof.consented then delete from family_private.records where profile_id=pid; delete from family_private.notifications where profile_id=pid; update family_private.contacts set opted_in=false,in_app=false,revision=revision+1 where profile_id=pid; end if;
  elsif op='grant' then
   if not prof.consented or b->>'confirmed' is distinct from 'true' or not family_private.valid_scopes(b->'scopes') or (select count(*) from family_private.grants where profile_id=pid)>=16 then raise insufficient_privilege; end if;
   select * into other from family_private.sessions where actor=(b->>'caregiver_id')::uuid and role='caregiver' and active and expires>stamp order by expires desc limit 1;
   if other.actor is null then raise insufficient_privilege; end if;
   insert into family_private.grants(id,profile_id,owner,owner_session,caregiver,caregiver_session,scopes,epoch,basis,expires)
    values(oid,pid,a,s,other.actor,other.session,b->'scopes',prof.revision,'owner_consent',least(other.expires,(family_private.ctx()->>'expires')::bigint));
  elsif op='revoke' then
   select * into chosen_grant from family_private.grants where id=(b->>'grant_id')::uuid and profile_id=pid and owner=a for update;
   if chosen_grant.id is null or chosen_grant.revision<>(b->>'expected_revision')::int or b->>'confirmed' is distinct from 'true' then raise serialization_failure; end if;
   update family_private.grants set active=false,revision=revision+1 where id=chosen_grant.id;
   update family_private.selections set profile_id=null,revision=revision+1,context=gen_random_uuid() where profile_id=pid and actor=chosen_grant.caregiver and session=chosen_grant.caregiver_session;
  elsif op='contact' then
   if not prof.consented or b->>'confirmed' is distinct from 'true' then raise insufficient_privilege; end if;
   if not exists(select 1 from family_private.grants where profile_id=pid and caregiver=(b->>'recipient_id')::uuid and active and epoch=prof.revision and scopes ? 'contacts.inbox' and expires>stamp) then raise insufficient_privilege; end if;
   insert into family_private.contacts(id,profile_id,owner,owner_session,recipient,label,opted_in,in_app) values(oid,pid,a,s,(b->>'recipient_id')::uuid,b->>'label',(b->>'opted_in')::boolean,(b->>'in_app')::boolean)
    on conflict(profile_id,recipient) do update set label=excluded.label,opted_in=excluded.opted_in,in_app=excluded.in_app,revision=family_private.contacts.revision+1;
  elsif op='record' then
   if not prof.consented or b->>'confirmed' is distinct from 'true' or (select count(*) from family_private.records where profile_id=pid)>=16 then raise insufficient_privilege; end if;
   insert into family_private.records(id,profile_id,owner,session,epoch,wording) values(oid,pid,a,s,prof.revision,b->>'wording');
  elsif op='notify' then
   if not family_private.allowed(pid,'emergency.notify') or (b->>'context')::uuid is distinct from sel.context or (select count(*) from family_private.notifications where profile_id=pid)>=32 then raise insufficient_privilege; end if;
   insert into family_private.notifications(profile_id,contact_id,operation_id,actor,session,recipient,epoch)
    select pid,c.id,oid,a,s,c.recipient,prof.revision from family_private.contacts c where c.profile_id=pid and c.opted_in and c.in_app
     and exists(select 1 from family_private.grants g where g.profile_id=pid and g.caregiver=c.recipient and g.active and g.epoch=prof.revision and g.scopes ? 'contacts.inbox' and g.expires>stamp and family_private.live(g.caregiver,g.caregiver_session)) on conflict do nothing;
  elsif op='checkin' then
   if k<>'caregiver' or not family_private.allowed(pid,'checkins.write') or b->>'confirmed' is distinct from 'true' then raise insufficient_privilege; end if;
   mid:=(b->>'plan_id')::uuid;
   select * into chosen_grant from family_private.grants where profile_id=pid and caregiver=a and caregiver_session=s and active and epoch=prof.revision and scopes ? 'checkins.write' and expires>stamp order by id limit 1 for update;
   if chosen_grant.id is null or not family_private.clinical_open(pid,mid) then raise insufficient_privilege; end if;
   select id,patient_id,profile_id,revision,consent_revision,schedule,window_seconds,state into plan.id,plan.patient_id,plan.profile_id,plan.revision,plan.consent_revision,plan.schedule,plan.window_seconds,plan.state from monitoring_private.plans where id=mid;
   select * into job from monitoring_private.jobs where id=(b->>'job_id')::uuid and plan_id=mid for update;
   if plan.revision<>(b->>'expected_revision')::int or plan.state not in ('scheduled','active') or job.id is null or job.state not in ('delivered','suppressed') or job.due_at+plan.window_seconds<stamp then raise serialization_failure; end if;
   if b->>'status' not in ('completed','declined') or jsonb_typeof(b->'answers')<>'object' then raise check_violation; end if;
   if b->>'status'='completed' and ((select array_agg(key order by key) from jsonb_object_keys(b->'answers') key) is distinct from (select array_agg(q order by q) from jsonb_array_elements_text(plan.schedule->'questions') q)) then raise check_violation; end if;
   insert into monitoring_private.observations(plan_id,job_id,patient_id,profile_id,answers,status,origin,verification,source_revision,consent_revision,reporter_id,grant_id,grant_revision)
    values(mid,job.id,plan.patient_id,pid,b->'answers',b->>'status','caregiver_reported','unverified',plan.revision,plan.consent_revision,a,chosen_grant.id,chosen_grant.revision);
   update monitoring_private.jobs set state=b->>'status',responded_at=clock_timestamp() where id=job.id;
  elsif op<>'workspace' then raise insufficient_privilege; end if;
  if oid is not null and rec.actor is null and oldop<>'workspace' then
   insert into family_private.operations values(a,s,oid,fp);
   insert into family_private.events(actor,session,profile_id,action,reference) values(a,s,pid,oldop,coalesce((b->>'grant_id')::uuid,oid));
  end if;
 end if;
 if op='workspace' or oldop in ('consent','grant','revoke','contact','record','notify','checkin') then
  if family_private.allowed(pid,'appointments.read') then
   select coalesce(jsonb_agg(jsonb_build_object('id',ap.id,'revision',ap.revision,'provider_name',ap.provider_name,'slot',ap.slot,'state',ap.state,'label','SIMULATED — NOT A REAL APPOINTMENT.')),'[]') into appts
    from appointment_private.appointments ap join appointment_private.scopes sc on sc.actor=ap.actor and sc.profile=ap.profile and sc.session=ap.session
    where ap.profile=pid and ap.actor=prof.owner and sc.granted and sc.revision=ap.epoch and ap.session=case when k='patient' then s else (select owner_session from family_private.grants where profile_id=pid and caregiver=a and caregiver_session=s and active and epoch=prof.revision and scopes ? 'appointments.read' and expires>stamp limit 1) end;
  end if;
  if family_private.allowed(pid,'followups.read') then
   select coalesce(jsonb_agg(jsonb_build_object('id',mp.id,'revision',mp.revision,'state',mp.state,'schedule',mp.schedule,'in_app_reminders',mp.in_app_reminders,
    'jobs',coalesce((select jsonb_agg(jsonb_build_object('id',j.id,'due_at',j.due_at,'state',j.state,'delivered_at',case when mp.in_app_reminders then j.delivered_at else null end,'missed_at',j.missed_at) order by j.due_at) from monitoring_private.jobs j where j.plan_id=mp.id),'[]'))),'[]') into plans
    from monitoring_private.plans mp where mp.profile_id=pid and family_private.clinical_open(pid,mp.id);
  end if;
  return jsonb_build_object('profile_id',pid,'context',sel.context,'selection_revision',sel.revision,'profile_revision',prof.revision,
   'appointments',appts,'plans',plans,'records',case when k='patient' and prof.owner=a and prof.consented then coalesce((select jsonb_agg(to_jsonb(r)-'owner'-'session' order by recorded_at) from family_private.records r where r.profile_id=pid and r.session=s and r.epoch=prof.revision),'[]') else '[]'::jsonb end,
   'contacts',case when k='patient' and prof.owner=a then coalesce((select jsonb_agg(to_jsonb(c)-'owner'-'owner_session') from family_private.contacts c where c.profile_id=pid),'[]') else '[]'::jsonb end,
   'notifications',coalesce((select jsonb_agg(jsonb_build_object('id',n.id,'label',n.label,'recorded_at',n.recorded_at,'profile_id',n.profile_id)) from family_private.notifications n where n.profile_id=pid and n.epoch=prof.revision and family_private.allowed(pid,'contacts.inbox') and (n.recipient=a or prof.owner=a) and exists(select 1 from family_private.contacts c where c.id=n.contact_id and c.opted_in and c.in_app)),'[]'));
 end if;
 return jsonb_build_object('actor_id',a,'role',k,'selection_revision',sel.revision,'active',case when sel.profile_id is null or not family_private.visible_profile(sel.profile_id) then null else jsonb_build_object('profile_id',sel.profile_id,'revision',sel.revision,'context',sel.context) end,
 'profiles',coalesce((select jsonb_agg(jsonb_build_object('id',x.id,'label',x.label,'kind',x.kind,'consented',x.consented,'revision',x.revision,'owned',x.owner=a)) from family_private.profiles x where family_private.visible_profile(x.id)),'[]'),
 'grants',coalesce((select jsonb_agg(to_jsonb(x)-'owner_session'-'caregiver_session') from family_private.grants x where (x.owner=a and k='patient') or (x.caregiver=a and x.caregiver_session=s and x.active and family_private.visible_profile(x.profile_id))),'[]'),
 'guardians',coalesce((select jsonb_agg(to_jsonb(x)-'caregiver_session') from family_private.guardians x where k='admin' or (k='caregiver' and x.caregiver=a and x.caregiver_session=s)),'[]'));
end $$;
reset role;
grant usage on schema family_private to ezcare_family_runtime;
grant execute on function family_private.ctx,family_private.actor,family_private.allowed,family_private.visible_profile,family_private.dispatch to ezcare_family_runtime;
grant select on family_private.profiles,family_private.selections,family_private.grants,family_private.records to ezcare_family_runtime;
