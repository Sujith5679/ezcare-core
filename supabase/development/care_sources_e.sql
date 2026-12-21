-- Explicit retained synthetic intake/transcription packet, not general chart access.
do $$ begin if current_database()<>'ezcare_clinical_synthetic' then raise exception 'Isolated database required'; end if; end $$;
create role ezcare_source_owner nologin noinherit nobypassrls;
create role ezcare_source_runtime nologin noinherit nobypassrls;
create schema source_private authorization ezcare_source_owner;
revoke all on schema source_private from public;
grant usage on schema care_private,memory_private,family_private to ezcare_source_owner;
grant execute on function care_private.actor(),care_private.kind(),care_private.ctx(),care_private.eligible(uuid,int,int) to ezcare_source_owner;
grant select on care_private.doctors,care_private.verifications to ezcare_source_owner;
grant select(id,owner,family_profile,consent,revision,consent_epoch) on memory_private.profiles to ezcare_source_owner;
grant select(id,owner,consented,revision) on family_private.profiles to ezcare_source_owner;
grant execute on function family_private.lock_memory_scope() to ezcare_source_owner;
create policy source_doctors on care_private.doctors for select to ezcare_source_owner using(care_private.actor() is not null);
create policy source_doctors on care_private.verifications for select to ezcare_source_owner using(care_private.actor() is not null);
set local role ezcare_source_owner;
alter default privileges in schema source_private revoke execute on functions from public;
create table source_private.packets(
 id uuid primary key, patient uuid not null, profile uuid not null, family_revision int not null,
 memory_profile uuid not null, memory_revision int not null, memory_epoch int not null,
 doctor uuid not null, doctor_revision int not null, verification_revision int not null,
 snapshot jsonb not null check(length(snapshot::text)<=120000), snapshot_sha256 text not null,
 revision int not null default 1, draft jsonb, case_id uuid unique, active boolean not null default true,
 expires_at bigint not null, recorded_at timestamptz not null default clock_timestamp()
);
create table source_private.events(id bigint generated always as identity primary key,packet_id uuid not null,
 actor uuid not null,action text not null,revision int not null,recorded_at timestamptz not null default clock_timestamp());
alter table source_private.packets enable row level security;
alter table source_private.packets force row level security;
alter table source_private.events enable row level security;
alter table source_private.events force row level security;
create policy source_scope on source_private.packets to ezcare_source_owner
 using((care_private.kind()='patient' and patient=care_private.actor() and profile=(care_private.ctx()->>'profile')::uuid)
 or(care_private.kind()='doctor' and doctor=care_private.actor() and care_private.eligible(doctor,doctor_revision,verification_revision)))
 with check((care_private.kind()='patient' and patient=care_private.actor() and profile=(care_private.ctx()->>'profile')::uuid)
 or(care_private.kind()='doctor' and doctor=care_private.actor() and care_private.eligible(doctor,doctor_revision,verification_revision)));
create policy source_event on source_private.events for insert to ezcare_source_owner
 with check(actor=care_private.actor() and exists(select 1 from source_private.packets p where p.id=packet_id));
reset role;
-- Read-only metadata predicate for existing case/review/delivery RLS. It returns
-- one boolean, never a packet body, and cannot be assumed by request roles.
create role ezcare_source_metadata nologin noinherit nobypassrls;
grant usage on schema source_private,care_private,memory_private,family_private to ezcare_source_metadata;
grant select on source_private.packets to ezcare_source_metadata;
grant select(id,owner,family_profile,consent,revision,consent_epoch) on memory_private.profiles to ezcare_source_metadata;
grant select(id,owner,consented,revision) on family_private.profiles to ezcare_source_metadata;
grant select on care_private.doctors,care_private.verifications to ezcare_source_metadata;
grant execute on function care_private.ctx(),care_private.actor(),care_private.kind(),care_private.eligible(uuid,int,int) to ezcare_source_metadata;
create policy metadata_lookup on source_private.packets for select to ezcare_source_metadata
 using(case_id=nullif(current_setting('ezcare.source_case_lookup',true),'')::uuid);
create policy source_metadata_lookup on memory_private.profiles for select to ezcare_source_metadata
 using(exists(select 1 from source_private.packets p where p.memory_profile=profiles.id));
create policy source_metadata_lookup on family_private.profiles for select to ezcare_source_metadata
 using(exists(select 1 from source_private.packets p where p.profile=profiles.id));
create policy source_metadata_lookup on care_private.doctors for select to ezcare_source_metadata using(care_private.actor() is not null);
create policy source_metadata_lookup on care_private.verifications for select to ezcare_source_metadata using(care_private.actor() is not null);
create policy source_memory_metadata on memory_private.profiles for select to ezcare_source_owner
 using(owner=care_private.actor() or exists(select 1 from source_private.packets p where p.memory_profile=profiles.id));
create policy source_family_metadata on family_private.profiles for select to ezcare_source_owner
 using(owner=care_private.actor() or exists(select 1 from source_private.packets p where p.profile=profiles.id));
set local role ezcare_source_owner;
create function source_private.fresh(s source_private.packets) returns boolean language sql stable set search_path=pg_catalog as $$
 select s.active and s.expires_at>extract(epoch from clock_timestamp()) and exists(
 select 1 from memory_private.profiles m join family_private.profiles f on f.id=m.family_profile
 where m.id=s.memory_profile and m.owner=s.patient and f.id=s.profile and f.owner=s.patient
 and m.consent and f.consented and m.revision=s.memory_revision and m.consent_epoch=s.memory_epoch and f.revision=s.family_revision)
 and care_private.eligible(s.doctor,s.doctor_revision,s.verification_revision);
$$;
create function source_private.dispatch(p jsonb) returns jsonb language plpgsql security definer set search_path=pg_catalog as $$
declare a uuid:=care_private.actor(); k text:=care_private.kind(); op text:=p->>'action'; b jsonb:=p->'body'; s source_private.packets; snap text;
begin
 if a is null or k not in ('patient','doctor') then raise insufficient_privilege; end if;
 if k='patient' then
  perform set_config('ezcare.family_context',(care_private.ctx()||jsonb_build_object('family_revision',care_private.ctx()->'scope_revision'))::text,true);
  perform family_private.lock_memory_scope();
 end if;
 if op='list' then
  return jsonb_build_object('packets',coalesce((select jsonb_agg(jsonb_build_object('id',id,'patient_profile',profile,
   'doctor_id',doctor,'revision',revision,'case_id',case_id,'has_draft',draft is not null,'expires_at',expires_at,
   'source_current',source_private.fresh(packets),'snapshot_sha256',snapshot_sha256)) from source_private.packets),'[]'));
 elsif op='create' then
  if k<>'patient' or b->>'confirmed' is distinct from 'true' or (select count(*) from source_private.packets)>=8 then raise insufficient_privilege; end if;
  snap:=b->>'canonical_snapshot';
  if length(snap)>120000 or encode(sha256(convert_to(snap,'UTF8')),'hex') is distinct from b->>'snapshot_sha256'
  or (b->>'expires_at')::bigint>extract(epoch from clock_timestamp())+86401 then raise check_violation; end if;
  insert into source_private.packets(id,patient,profile,family_revision,memory_profile,memory_revision,memory_epoch,doctor,doctor_revision,verification_revision,snapshot,snapshot_sha256,expires_at)
  values((b->>'operation_id')::uuid,a,(care_private.ctx()->>'profile')::uuid,(care_private.ctx()->>'scope_revision')::int,
  (b->>'memory_profile')::uuid,(b->>'memory_revision')::int,(b->>'memory_epoch')::int,(b->>'doctor_id')::uuid,
  (b->>'doctor_revision')::int,(b->>'verification_revision')::int,snap::jsonb,b->>'snapshot_sha256',(b->>'expires_at')::bigint) returning * into s;
  if not source_private.fresh(s) then raise serialization_failure; end if;
 else
  select * into s from source_private.packets where
   (id=(b->>'id')::uuid or case_id=(b->>'case_id')::uuid or draft->>'id'=b->>'draft_id') for update;
  if s.id is null then raise insufficient_privilege; end if;
  if op='delete' then
   if k<>'patient' then raise insufficient_privilege; end if;
   -- Erase retained source and draft bodies; preserve only minimal event metadata.
   update source_private.packets set active=false,snapshot='{}',draft=null,revision=revision+1 where id=s.id;
  else
   if not source_private.fresh(s) then raise serialization_failure; end if;
   if op='save_draft' then
    if k<>'doctor' or s.draft is not null or s.revision<>(b->>'expected_revision')::int then raise serialization_failure; end if;
    if b->'draft'->'sources'->>'profile'<>s.memory_profile::text or (b->'draft'->'sources'->>'profile_revision')::int<>s.memory_revision
    or (b->'draft'->'sources'->>'consent_epoch')::int<>s.memory_epoch
    or (b->'draft'->>'expires_at')::bigint>s.expires_at then raise check_violation; end if;
    update source_private.packets set draft=b->'draft',case_id=(b->>'new_case_id')::uuid,revision=revision+1 where id=s.id returning * into s;
   elsif op='read' then
    -- Private packet/draft content is never returned under a patient database role.
    if k<>'doctor' then raise insufficient_privilege; end if;
    return to_jsonb(s);
   elsif op='check' then
    return jsonb_build_object('current',true,'case_id',s.case_id,'snapshot_sha256',s.snapshot_sha256,'revision',s.revision);
   else raise insufficient_privilege; end if;
  end if;
 end if;
 insert into source_private.events(packet_id,actor,action,revision) values(s.id,a,op,s.revision);
 return jsonb_build_object('id',s.id,'revision',s.revision);
end $$;
grant usage on schema source_private to ezcare_source_runtime;
grant execute on function source_private.dispatch(jsonb) to ezcare_source_runtime;
reset role;
grant execute on function source_private.fresh(source_private.packets) to ezcare_source_metadata;
grant create on schema source_private to ezcare_source_metadata;
set local role ezcare_source_metadata;
create function source_private.case_current(cid uuid) returns boolean language plpgsql security definer set search_path=pg_catalog as $$
declare s source_private.packets;
begin
 if care_private.actor() is null then return false; end if;
 perform set_config('ezcare.source_case_lookup',cid::text,true);
 select * into s from source_private.packets where case_id=cid;
 return s.id is null or source_private.fresh(s);
end $$;
revoke all on function source_private.case_current(uuid) from public;
grant execute on function source_private.case_current(uuid) to ezcare_care_owner,ezcare_care_runtime;
create function source_private.is_retained(cid uuid) returns boolean language plpgsql security definer set search_path=pg_catalog as $$
begin
 if care_private.actor() is null then return false; end if;
 perform set_config('ezcare.source_case_lookup',cid::text,true);
 return exists(select 1 from source_private.packets where case_id=cid);
end $$;
revoke all on function source_private.is_retained(uuid) from public;
grant execute on function source_private.is_retained(uuid) to ezcare_care_owner,ezcare_care_runtime;
reset role;
revoke create on schema source_private from ezcare_source_metadata;
grant usage on schema source_private to ezcare_care_owner,ezcare_care_runtime;
create policy retained_source_current on care_private.cases as restrictive to ezcare_care_owner,ezcare_care_runtime
 using(source_private.case_current(id) and (not source_private.is_retained(id) or state<>'assigned'
 or(care_private.kind()='patient' and patient_id=care_private.actor()) or family_private.live(patient_id,patient_session)))
 with check(source_private.case_current(id));
set local role ezcare_family_owner;
grant execute on function family_private.live(uuid,uuid) to ezcare_care_owner,ezcare_care_runtime;
reset role;
