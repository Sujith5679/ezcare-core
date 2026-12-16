-- Isolated development database only. Never apply to application/Auth/knowledge databases.
do $$ begin
  if current_database() <> 'ezcare_clinical_synthetic' then
    raise exception 'Isolated synthetic memory database required';
  end if;
end $$;
create role ezcare_memory_owner nologin noinherit nobypassrls;
create role ezcare_memory_runtime nologin noinherit nobypassrls;
create schema memory_private authorization ezcare_memory_owner;
revoke all on schema memory_private from public;
set local role ezcare_memory_owner;
alter default privileges in schema memory_private revoke execute on functions from public;

create function memory_private.actor() returns uuid language sql stable
set search_path = pg_catalog as $$
 select case when c->>'role' in ('doctor','admin') and c->>'aal'='aal2'
   and (c->>'expires')::bigint > extract(epoch from clock_timestamp())
   and (c->>'session')::uuid is not null then (c->>'actor')::uuid end
 from (select nullif(current_setting('ezcare.memory_context',true),'')::jsonb c) s;
$$;
create function memory_private.active() returns uuid language sql stable
set search_path = pg_catalog as $$
 select (nullif(current_setting('ezcare.memory_context',true),'')::jsonb->>'profile')::uuid;
$$;

create table memory_private.profiles (
 id uuid primary key default gen_random_uuid(), owner uuid not null,
 label text not null check (label ~ '^SYNTHETIC [[:alnum:]_. -]+$' and length(label)<=80),
 synthetic boolean not null default true check(synthetic),
 revision integer not null default 0, consent boolean not null default false,
 consent_epoch integer not null default 0, created_at timestamptz not null default clock_timestamp()
);
create table memory_private.consents (
 profile_id uuid not null references memory_private.profiles on delete cascade,
 owner uuid not null, revision integer not null, action text not null check(action in ('grant','revoke')),
 scope text not null check(scope='synthetic_record_storage_and_access'),
 notice_version text not null, session_id uuid not null, recorded_at timestamptz not null default clock_timestamp(),
 primary key(profile_id,revision)
);
create table memory_private.facts (
 profile_id uuid not null references memory_private.profiles on delete cascade,
 owner uuid not null, fact_id uuid not null, revision integer not null check(revision>0),
 consent_epoch integer not null, payload jsonb not null,
 recorded_at timestamptz not null default clock_timestamp(),
 primary key(profile_id,fact_id,revision)
);
create table memory_private.operations (
 owner uuid not null, operation_id uuid not null, profile_id uuid,
 fingerprint text not null, result jsonb not null,
 primary key(owner,operation_id)
);
alter table memory_private.profiles enable row level security;
alter table memory_private.profiles force row level security;
alter table memory_private.consents enable row level security;
alter table memory_private.consents force row level security;
alter table memory_private.facts enable row level security;
alter table memory_private.facts force row level security;
alter table memory_private.operations enable row level security;
alter table memory_private.operations force row level security;
create policy own_profiles on memory_private.profiles to ezcare_memory_runtime
 using(owner=memory_private.actor()) with check(owner=memory_private.actor());
create policy own_operations on memory_private.operations to ezcare_memory_runtime
 using(owner=memory_private.actor()) with check(owner=memory_private.actor());
create policy own_consents on memory_private.consents to ezcare_memory_runtime
 using(owner=memory_private.actor() and profile_id=memory_private.active())
 with check(owner=memory_private.actor() and profile_id=memory_private.active());
create policy authorized_facts on memory_private.facts to ezcare_memory_runtime
 using(owner=memory_private.actor() and profile_id=memory_private.active() and exists(
   select 1 from memory_private.profiles p where p.id=profile_id and p.consent
    and p.consent_epoch=facts.consent_epoch))
 with check(owner=memory_private.actor() and profile_id=memory_private.active() and exists(
   select 1 from memory_private.profiles p where p.id=profile_id and p.consent
    and p.consent_epoch=facts.consent_epoch)
   and payload->>'origin' in ('patient_reported','extracted','ai_inference')
   and payload->>'verification'=case when payload->>'origin'='patient_reported' then 'unverified' else 'review_required' end);
create index on memory_private.facts(profile_id,consent_epoch,fact_id,revision desc);

create function memory_private.fact_json(f memory_private.facts) returns jsonb language sql stable
set search_path = pg_catalog as $$
 select f.payload || jsonb_build_object('profile_id',f.profile_id,'fact_id',f.fact_id,
 'revision',f.revision,'recorded_at',f.recorded_at,'consent_epoch',f.consent_epoch,
 'consent_scope','synthetic_record_storage_and_access');
$$;

create function memory_private.dispatch(p jsonb) returns jsonb language plpgsql
security invoker set search_path=pg_catalog,memory_private as $$
declare
 a uuid:=memory_private.actor(); active_id uuid:=memory_private.active();
 op text:=p->>'action'; body jsonb:=coalesce(p->'body','{}');
 prof memory_private.profiles; prior memory_private.facts;
 receipt memory_private.operations; result jsonb; fid uuid; f jsonb;
 operation uuid:=(body->>'operation_id')::uuid; fingerprint text:=encode(sha256(convert_to(p::text,'UTF8')),'hex');
 rev integer; existing_count integer;
begin
 if a is null then raise insufficient_privilege; end if;
 -- Serialize each owner's bounded mutations, including quota and operation receipts.
 perform pg_advisory_xact_lock(hashtextextended(a::text,321));
 if op='list' then
  return jsonb_build_object('profiles',coalesce((select jsonb_agg(to_jsonb(x)-'owner' order by x.created_at)
   from (select * from memory_private.profiles where owner=a limit 8) x),'[]'));
 end if;
 if op<>'create' then
  select * into prof from memory_private.profiles where id=active_id and owner=a for update;
  if not found then raise insufficient_privilege; end if;
 end if;
 if op='meta' then return to_jsonb(prof)-'owner'; end if;
 if op in ('read','history') then
  if not prof.consent then raise insufficient_privilege; end if;
  if op='history' then
   result:=(select coalesce(jsonb_agg(memory_private.fact_json(x) order by x.revision),'[]')
    from (select * from memory_private.facts where profile_id=active_id and fact_id=(body->>'fact_id')::uuid
     order by revision desc limit 20) x);
  else
   result:=(select coalesce(jsonb_agg(memory_private.fact_json(x) order by x.recorded_at desc),'[]')
    from (select distinct on(fact_id) * from memory_private.facts where profile_id=active_id
     order by fact_id,revision desc) x);
  end if;
  return jsonb_build_object('profile',to_jsonb(prof)-'owner','facts',result);
 end if;
 if operation is null then raise check_violation; end if;
 if op in ('write','write_intake','delete_fact') and not prof.consent then raise insufficient_privilege; end if;
 select * into receipt from memory_private.operations where owner=a and operation_id=operation;
 if found then
  if receipt.fingerprint<>fingerprint or
    (op<>'create' and (receipt.result->>'consent_epoch')::int<>prof.consent_epoch) then raise serialization_failure; end if;
  return receipt.result;
 end if;
 if (select count(*) from memory_private.operations where owner=a)>=2048 then raise program_limit_exceeded; end if;
 if op='create' then
  if body->>'synthetic'<>'true' or (select count(*) from memory_private.profiles where owner=a)>=8 then raise check_violation; end if;
  insert into memory_private.profiles(owner,label) values(a,body->>'label') returning * into prof;
  active_id:=prof.id;
 else
  if prof.revision<>(body->>'expected_revision')::int then raise serialization_failure; end if;
  if op='consent' then
   if body->>'notice_version'<>'synthetic-clinical-memory-v1' or body->>'action' not in ('grant','revoke') then raise check_violation; end if;
   update memory_private.profiles set consent=body->>'action'='grant', revision=revision+1,
    consent_epoch=consent_epoch+1 where id=active_id returning * into prof;
   insert into memory_private.consents(profile_id,owner,revision,action,scope,notice_version,session_id)
    values(active_id,a,prof.revision,body->>'action','synthetic_record_storage_and_access',
     body->>'notice_version',(current_setting('ezcare.memory_context')::jsonb->>'session')::uuid);
  elsif op in ('write','write_intake') then
   if op='write_intake' and jsonb_array_length(body->'facts') not between 1 and 5 then raise check_violation; end if;
   for f in select value from jsonb_array_elements(case when op='write' then jsonb_build_array(body->'fact') else body->'facts' end) loop
   fid:=(f->>'fact_id')::uuid;
   select count(*) into existing_count from memory_private.facts where profile_id=active_id;
   if existing_count>=512 then raise program_limit_exceeded; end if;
   rev:=1;
   if fid is null then fid:=gen_random_uuid();
   else
    select * into prior from memory_private.facts where profile_id=active_id and fact_id=fid order by revision desc limit 1;
    if not found then raise insufficient_privilege; end if;
    if (prior.payload->>'category',prior.payload->>'key') is distinct from (f->>'category',f->>'key') then raise check_violation; end if;
    rev:=prior.revision+1;
   end if;
   if f->>'origin' not in ('patient_reported','extracted','ai_inference') or
    f->>'category' not in ('demographics','medical_history','allergies','current_medications','previous_medications','symptom_assessment','report_finding','document_reference','observation','risk_factors') or
    f->>'source_ref' not like 'synthetic:%' or length(f->>'source') not between 1 and 1000 or
    length(f->>'value') not between 1 and 1000 then raise check_violation; end if;
   f:=(f-'fact_id')||jsonb_build_object('verification',case when f->>'origin'='patient_reported' then 'unverified' else 'review_required' end,
    'observed_at',coalesce(f->>'observed_at',clock_timestamp()::text));
   insert into memory_private.facts(profile_id,owner,fact_id,revision,consent_epoch,payload)
    values(active_id,a,fid,rev,prof.consent_epoch,f);
   end loop;
   update memory_private.profiles set revision=revision+1 where id=active_id returning * into prof;
  elsif op='delete_fact' then
   delete from memory_private.facts where profile_id=active_id and fact_id=(body->>'fact_id')::uuid;
   if not found then raise insufficient_privilege; end if;
   update memory_private.profiles set revision=revision+1 where id=active_id returning * into prof;
  elsif op='erase' then
   delete from memory_private.facts where profile_id=active_id;
   -- FK cascade erases all revisions even when consent was revoked (SELECT is denied).
   delete from memory_private.profiles where id=active_id;
   delete from memory_private.operations where owner=a and profile_id=active_id;
  else raise check_violation;
  end if;
 end if;
 result:=jsonb_build_object('profile_id',active_id,'revision',prof.revision,'consent_epoch',prof.consent_epoch,'fact_id',fid);
 insert into memory_private.operations values(a,operation,active_id,fingerprint,result);
 return result;
end $$;
grant usage on schema memory_private to ezcare_memory_runtime;
grant execute on all functions in schema memory_private to ezcare_memory_runtime;
grant select,insert,update,delete on memory_private.profiles to ezcare_memory_runtime;
grant select,insert,delete on memory_private.facts, memory_private.operations to ezcare_memory_runtime;
grant select,insert on memory_private.consents to ezcare_memory_runtime;
reset role;
