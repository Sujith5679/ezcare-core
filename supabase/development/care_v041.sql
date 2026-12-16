-- Isolated synthetic development database only; application/Auth/knowledge are untouched.
do $$ begin if current_database()<>'ezcare_clinical_synthetic' then raise exception 'Isolated database required'; end if; end $$;
do $$ begin if not exists(select 1 from pg_roles where rolname='ezcare_care_owner') then create role ezcare_care_owner nologin noinherit nobypassrls; end if; end $$;
do $$ begin if not exists(select 1 from pg_roles where rolname='ezcare_care_runtime') then create role ezcare_care_runtime nologin noinherit nobypassrls; end if; end $$;
create schema care_private authorization ezcare_care_owner;
revoke all on schema care_private from public;
grant usage on schema memory_private to ezcare_care_owner;
grant select(id,owner,revision,consent,consent_epoch) on memory_private.profiles to ezcare_care_owner;
set local role ezcare_care_owner;
alter default privileges in schema care_private revoke execute on functions from public;
create function care_private.ctx() returns jsonb language sql stable set search_path=pg_catalog as $$ select nullif(current_setting('ezcare.care_context',true),'')::jsonb $$;
create function care_private.actor() returns uuid language sql stable set search_path=pg_catalog as $$
select case when (c->>'expires')::bigint>extract(epoch from clock_timestamp()) and (c->>'session')::uuid is not null and ((c->>'role'='patient' and c->>'aal' in ('aal1','aal2')) or (c->>'role' in ('doctor','admin') and c->>'aal'='aal2')) then (c->>'actor')::uuid end from (select care_private.ctx() c) s $$;
create function care_private.kind() returns text language sql stable set search_path=pg_catalog as $$ select care_private.ctx()->>'role' $$;
create table care_private.actors(id uuid primary key, role text not null, profile_id uuid);
create table care_private.doctors(id uuid primary key, revision int not null, data jsonb not null check(data->>'synthetic'='true' and data->>'display_name' like 'SYNTHETIC %' and data->>'registration' like 'SYNTHETIC-%'));
create table care_private.verifications(doctor_id uuid primary key references care_private.doctors, revision int not null, status text not null check(status in ('pending','simulated_verified','rejected','suspended')), history jsonb not null default '[]');
create function care_private.eligible(d uuid, r int, v int) returns boolean language sql stable set search_path=pg_catalog as $$ select exists(select 1 from care_private.doctors p join care_private.verifications s on s.doctor_id=p.id where p.id=d and p.revision=r and s.revision=v and s.status='simulated_verified' and (p.data->>'available_from')::timestamptz<=clock_timestamp() and (p.data->>'available_until')::timestamptz>clock_timestamp()) $$;
create table care_private.cases(
 id uuid primary key, patient_id uuid not null, patient_profile uuid not null, creator uuid not null,
 source_profile uuid not null, source_revision int not null, source_epoch int not null,
 source_session uuid not null, access_expires timestamptz not null, target jsonb not null,
 state text not null default 'offered' check(state in ('offered','assigned','withdrawn','cancelled','invalidated')),
 revision int not null default 0, consent boolean not null default false, consent_revision int not null default 0,
 doctor_id uuid, doctor_revision int, verification_revision int, preferences jsonb, patient_session uuid, patient_expires timestamptz,
 last_operation uuid, last_fingerprint text, events jsonb not null default '[]', created_at timestamptz not null default clock_timestamp()
);
create table care_private.payloads(case_id uuid primary key references care_private.cases on delete cascade, content jsonb not null);
alter table care_private.actors enable row level security; alter table care_private.actors force row level security;
alter table care_private.doctors enable row level security; alter table care_private.doctors force row level security;
alter table care_private.verifications enable row level security; alter table care_private.verifications force row level security;
alter table care_private.cases enable row level security; alter table care_private.cases force row level security;
alter table care_private.payloads enable row level security; alter table care_private.payloads force row level security;
create policy actor_self on care_private.actors to ezcare_care_runtime using(id=care_private.actor() or (role='patient' and care_private.kind()='doctor')) with check(id=care_private.actor() and role=care_private.kind());
create policy doctor_read on care_private.doctors for select to ezcare_care_runtime using(care_private.actor() is not null);
create policy doctor_insert on care_private.doctors for insert to ezcare_care_runtime with check(id=care_private.actor() and care_private.kind()='doctor');
create policy doctor_update on care_private.doctors for update to ezcare_care_runtime using(id=care_private.actor() and care_private.kind()='doctor') with check(id=care_private.actor());
create policy verification_read on care_private.verifications for select to ezcare_care_runtime using(care_private.actor() is not null);
create policy verification_insert on care_private.verifications for insert to ezcare_care_runtime with check(doctor_id=care_private.actor() and status='pending' and care_private.kind()='doctor');
create policy verification_update on care_private.verifications for update to ezcare_care_runtime using((care_private.kind()='admin' and doctor_id<>care_private.actor()) or (doctor_id=care_private.actor() and care_private.kind()='doctor')) with check(care_private.kind()='admin' or status='pending');
create policy case_scope on care_private.cases for select to ezcare_care_runtime using(
 (patient_id=care_private.actor() and care_private.kind()='patient') or (creator=care_private.actor() and care_private.kind()='doctor') or (doctor_id=care_private.actor() and care_private.kind()='doctor' and state='assigned' and consent and care_private.eligible(doctor_id,doctor_revision,verification_revision))
);
create policy case_insert on care_private.cases for insert to ezcare_care_runtime with check(creator=care_private.actor() and care_private.kind()='doctor' and state='offered' and not consent and doctor_id is null);
create policy case_update on care_private.cases for update to ezcare_care_runtime using((patient_id=care_private.actor() and care_private.kind()='patient') or (creator=care_private.actor() and care_private.kind()='doctor')) with check((patient_id=care_private.actor() and care_private.kind()='patient') or (creator=care_private.actor() and care_private.kind()='doctor' and state='invalidated' and not consent));
create policy owner_case_scope on care_private.cases for select to ezcare_care_owner using(care_private.actor() in(patient_id,creator));
create policy owner_payload_select on care_private.payloads for select to ezcare_care_owner using(true);
create policy owner_payload_delete on care_private.payloads for delete to ezcare_care_owner using(true);
create function care_private.purge(cid uuid) returns void language plpgsql security definer set search_path=pg_catalog as $$ begin
 if not exists(select 1 from care_private.cases where id=cid and care_private.actor() in(patient_id,creator)) then raise insufficient_privilege; end if;
 delete from care_private.payloads where case_id=cid;
end $$;
create function care_private.immutable_case() returns trigger language plpgsql set search_path=pg_catalog as $$ begin
 if (old.id,old.patient_id,old.patient_profile,old.creator,old.source_profile,old.source_revision,old.source_epoch,old.source_session,old.access_expires,old.target) is distinct from (new.id,new.patient_id,new.patient_profile,new.creator,new.source_profile,new.source_revision,new.source_epoch,new.source_session,new.access_expires,new.target) then raise insufficient_privilege; end if;
 return new;
end $$;
create trigger immutable_case before update on care_private.cases for each row execute function care_private.immutable_case();
-- Runtime receives source metadata columns only, never clinical memory facts/labels.
create policy payload_read on care_private.payloads for select to ezcare_care_runtime using(exists(
 select 1 from care_private.cases c join memory_private.profiles p on p.id=c.source_profile
 where c.id=case_id and c.state='assigned' and c.consent and c.doctor_id=care_private.actor() and care_private.kind()='doctor'
 and c.access_expires>clock_timestamp() and c.patient_expires>clock_timestamp() and care_private.eligible(c.doctor_id,c.doctor_revision,c.verification_revision)
 and p.consent and p.revision=c.source_revision and p.consent_epoch=c.source_epoch));
create policy payload_insert on care_private.payloads for insert to ezcare_care_runtime with check(exists(select 1 from care_private.cases c where c.id=case_id and c.patient_id=care_private.actor() and care_private.kind()='patient' and c.state='assigned' and c.consent and content->'review_target'=c.target and content->'sources'->>'profile'=c.source_profile::text));
create policy payload_delete on care_private.payloads for delete to ezcare_care_runtime using(exists(select 1 from care_private.cases c where c.id=case_id and care_private.actor() in(c.patient_id,c.creator)));

create policy owner_doctor_read on care_private.doctors for select to ezcare_care_owner using(care_private.actor() is not null);
create policy owner_verification_read on care_private.verifications for select to ezcare_care_owner using(care_private.actor() is not null);
create policy owner_doctor_lock on care_private.doctors for update to ezcare_care_owner using(care_private.actor() is not null) with check(false);
create policy owner_verification_lock on care_private.verifications for update to ezcare_care_owner using(care_private.actor() is not null) with check(false);
create function care_private.lock_doctor(did uuid) returns void language plpgsql security definer set search_path=pg_catalog as $$ begin
 if care_private.actor() is null or care_private.kind()<>'patient' then raise insufficient_privilege; end if;
 perform 1 from care_private.doctors where id=did for update;
 perform 1 from care_private.verifications where doctor_id=did for update;
end $$;

create function care_private.dispatch(p jsonb) returns jsonb language plpgsql security invoker set search_path=pg_catalog,care_private as $$
declare a uuid:=care_private.actor(); k text:=care_private.kind(); op text:=p->>'action'; b jsonb:=coalesce(p->'body','{}');
 c care_private.cases; d care_private.doctors; v care_private.verifications; receiver care_private.actors;
 cid uuid:=(b->>'case_id')::uuid; did uuid:=(b->>'doctor_id')::uuid; fingerprint text:=encode(sha256(convert_to(b::text,'UTF8')),'hex'); result jsonb;
begin
 if a is null then raise insufficient_privilege; end if;
 perform pg_advisory_xact_lock(hashtextextended(a::text,441));
 if op='register' then
  insert into care_private.actors values(a,k,(b->>'profile_id')::uuid) on conflict(id) do update set role=excluded.role,profile_id=excluded.profile_id;
  return '{}';
 elsif op='doctors' then
  return jsonb_build_object('doctors',coalesce((select jsonb_agg(jsonb_build_object('id',dp.id,'revision',dp.revision,'profile',dp.data,'verification_revision',vr.revision,'status',vr.status,'verification_label','FICTIONAL verification only; not medical registration')) from care_private.doctors dp join care_private.verifications vr on vr.doctor_id=dp.id),'[]'));
 elsif op='profile' then
  if k<>'doctor' then raise insufficient_privilege; end if;
  select * into d from care_private.doctors where id=a for update;
  if coalesce(d.revision,0)<>(b->>'expected_revision')::int then raise serialization_failure; end if;
  insert into care_private.doctors values(a,1,b-'expected_revision') on conflict(id) do update set revision=doctors.revision+1,data=excluded.data;
  insert into care_private.verifications values(a,1,'pending','[]') on conflict(doctor_id) do update set revision=verifications.revision+1,status='pending';
  return '{}';
 elsif op='verify' then
  if k<>'admin' or a=did then raise insufficient_privilege; end if;
  select * into v from care_private.verifications where doctor_id=did for update;
  if not found or v.revision<>(b->>'expected_revision')::int then raise serialization_failure; end if;
  if jsonb_array_length(v.history)>=32 or b->>'decision' not in ('simulated_verified','rejected','suspended') then raise check_violation; end if;
  update care_private.verifications set status=b->>'decision',revision=revision+1,history=history||jsonb_build_array(jsonb_build_object('actor',a,'status',b->>'decision','reason',b->>'reason','recorded_at',clock_timestamp())) where doctor_id=did;
  return '{}';
 elsif op='list' then
  if k='admin' then return jsonb_build_object('cases','[]'::jsonb); end if;
  return jsonb_build_object('cases',coalesce((select jsonb_agg(to_jsonb(x)-'last_fingerprint') from (select * from care_private.cases order by created_at desc limit 32) x),'[]'));
 elsif op='offer' then
  if k<>'doctor' then raise insufficient_privilege; end if;
  select * into d from care_private.doctors where id=a;
  select * into v from care_private.verifications where doctor_id=a;
  if v.status is distinct from 'simulated_verified' then raise insufficient_privilege; end if;
  select * into receiver from care_private.actors where id=(b->>'patient_id')::uuid and role='patient';
  if not found or receiver.profile_id is null then raise insufficient_privilege; end if;
  if (select count(*) from care_private.cases where creator=a)>=128 then raise check_violation; end if;
  insert into care_private.cases(id,patient_id,patient_profile,creator,source_profile,source_revision,source_epoch,source_session,access_expires,target,last_operation,last_fingerprint)
  values(cid,receiver.id,receiver.profile_id,a,(b->>'source_profile')::uuid,(b->>'source_revision')::int,(b->>'source_epoch')::int,(b->>'source_session')::uuid,(b->>'access_expires')::timestamptz,b->'target',(b->>'operation_id')::uuid,fingerprint)
  on conflict(id) do nothing;
  select * into c from care_private.cases where id=cid;
  if c.creator<>a or c.last_fingerprint<>fingerprint then raise serialization_failure; end if;
  return to_jsonb(c)-'last_fingerprint';
 end if;
 if op in ('assign','end','invalidate') then
  select * into c from care_private.cases where id=cid for update;
 else
  select * into c from care_private.cases where id=cid;
 end if;
 if not found then raise insufficient_privilege; end if;
 if op='meta' then return to_jsonb(c)-'last_fingerprint'; end if;
 if op='invalidate' then
  if a not in(c.patient_id,c.creator) then raise insufficient_privilege; end if;
  perform care_private.purge(cid);
  update care_private.cases set state='invalidated',consent=false,revision=revision+1 where id=cid;
 elsif op='body' then
  if k<>'doctor' or c.doctor_id<>a or b->>'source_checked'<>c.target->>'content_sha256' then raise insufficient_privilege; end if;
  select content into result from care_private.payloads where case_id=cid;
  if result is null then raise insufficient_privilege; end if;
  return result;
 elsif op in ('assign','end') then
  if k<>'patient' or c.patient_id<>a or c.patient_profile<>(b->>'profile_id')::uuid then raise insufficient_privilege; end if;
  if c.last_operation=(b->>'operation_id')::uuid then
   if c.last_fingerprint<>fingerprint then raise serialization_failure; end if;
   return to_jsonb(c)-'last_fingerprint';
  end if;
  if c.revision<>(b->>'expected_revision')::int or (op='assign' and c.access_expires<=clock_timestamp()) then raise serialization_failure; end if;
  if op='assign' then
   if c.state not in ('offered','assigned') or b->>'confirmed'<>'true' or b->>'consent_scope'<>'synthetic_case_assignment' or b->'target'<>c.target then raise check_violation; end if;
   perform care_private.lock_doctor(did);
   select * into d from care_private.doctors where id=did;
   if not found then raise insufficient_privilege; end if;
   select * into v from care_private.verifications where doctor_id=did;
   if not found then raise insufficient_privilege; end if;
   if not care_private.eligible(did,(b->>'doctor_revision')::int,(b->>'verification_revision')::int) or not (d.data->'specialties' ? (b->'preferences'->>'specialty')) or not (d.data->'languages' ? (b->'preferences'->>'language')) or (d.data->>'fee_inr')::int>(b->'preferences'->>'max_fee_inr')::int or (nullif(b->'preferences'->>'location','') is not null and d.data->>'location'<>b->'preferences'->>'location') then raise serialization_failure; end if;
   perform care_private.purge(cid);
   update care_private.cases set state='assigned',doctor_id=did,doctor_revision=d.revision,verification_revision=v.revision,preferences=b->'preferences',patient_session=(care_private.ctx()->>'session')::uuid,patient_expires=to_timestamp((care_private.ctx()->>'expires')::bigint),consent=true,consent_revision=consent_revision+1,revision=revision+1,last_operation=(b->>'operation_id')::uuid,last_fingerprint=fingerprint,events=events||jsonb_build_array(jsonb_build_object('state','assigned','doctor',did,'actor',a,'session',care_private.ctx()->>'session','scope','synthetic_case_assignment','at',clock_timestamp())) where id=cid;
   insert into care_private.payloads values(cid,b->'payload');
  else
   if b->>'action' not in ('withdrawn','cancelled') then raise check_violation; end if;
   perform care_private.purge(cid);
   update care_private.cases set state=b->>'action',consent=false,consent_revision=consent_revision+1,revision=revision+1,last_operation=(b->>'operation_id')::uuid,last_fingerprint=fingerprint,events=events||jsonb_build_array(jsonb_build_object('state',b->>'action','actor',a,'at',clock_timestamp())) where id=cid;
  end if;
  if jsonb_array_length(c.events)>=20 then raise check_violation; end if;
 else raise insufficient_privilege;
 end if;
 select * into c from care_private.cases where id=cid;
 return to_jsonb(c)-'last_fingerprint';
end $$;
grant usage on schema care_private to ezcare_care_runtime;
grant execute on all functions in schema care_private to ezcare_care_runtime;
grant select,insert,update on care_private.actors,care_private.doctors,care_private.verifications,care_private.cases to ezcare_care_runtime;
grant select,insert,delete on care_private.payloads to ezcare_care_runtime;
reset role;
-- A narrowly scoped metadata bridge for immediate source-consent/revision checks in payload RLS.
grant usage on schema memory_private to ezcare_care_runtime;
grant select(id,owner,revision,consent,consent_epoch) on memory_private.profiles to ezcare_care_runtime;
create policy case_source_metadata on memory_private.profiles for select to ezcare_care_runtime using(exists(select 1 from care_private.cases c where c.source_profile=profiles.id));
reset role;
