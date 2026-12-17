-- Isolated synthetic follow-ups only; no external notification/action adapter.
do $$ begin if current_database()<>'ezcare_clinical_synthetic' then raise exception 'Isolated database required'; end if; end $$;
create role ezcare_monitoring_owner nologin noinherit nobypassrls;
create role ezcare_monitoring_worker nologin noinherit nobypassrls;
create schema monitoring_private authorization ezcare_monitoring_owner;
revoke all on schema monitoring_private from public;
grant usage,create on schema monitoring_private to ezcare_care_owner;
set local role ezcare_care_owner;
create function monitoring_private.source_current(cid uuid,ar int,did uuid,dr int,sha text) returns boolean language sql stable security definer set search_path=pg_catalog as $$
 select care_private.review_access(cid,ar) and care_private.delivery_access(did) and exists(
 select 1 from care_private.delivery_heads d where d.id=did and d.case_id=cid and d.assignment_revision=ar
 and d.revision=dr and d.artifact_sha256=sha and d.state in ('released','acknowledged'));
$$;
revoke all on function monitoring_private.source_current from public;
reset role;
revoke create on schema monitoring_private from ezcare_care_owner;
grant usage on schema care_private to ezcare_monitoring_owner;
grant references(id) on care_private.cases to ezcare_monitoring_owner;
grant execute on function care_private.actor,care_private.kind,care_private.ctx,monitoring_private.source_current to ezcare_monitoring_owner;
set local role ezcare_monitoring_owner;
alter default privileges in schema monitoring_private revoke execute on functions from public;
create table monitoring_private.plans(
 id uuid primary key, case_id uuid not null references care_private.cases on delete cascade,
 assignment_revision int not null, patient_id uuid not null, profile_id uuid not null, doctor_id uuid not null,
 patient_session uuid not null, doctor_session uuid not null, revision int not null default 1,
 state text not null default 'scheduled' check(state in ('scheduled','active','paused','completed','cancelled','expired')),
 consented boolean not null default false, consent_revision int not null default 0, in_app_reminders boolean not null default false,
 schedule jsonb not null, plan_sha256 text not null, source_id uuid not null, source_revision int not null, source_sha256 text not null,
 appointment_binding jsonb, auth_until bigint not null, ends_at bigint not null, window_seconds int not null,
 reason text, request_sha256 text not null, last_checked timestamptz not null default '-infinity', created_at timestamptz not null default clock_timestamp()
);
create table monitoring_private.sources(plan_id uuid primary key references monitoring_private.plans on delete cascade, target jsonb not null);
create table monitoring_private.jobs(
 id uuid primary key default gen_random_uuid(), plan_id uuid not null references monitoring_private.plans on delete cascade,
 occurrence int not null, due_at bigint not null, state text not null default 'pending'
 check(state in ('pending','processing','delivered','suppressed','completed','declined','missed','failed','cancelled')),
 attempts int not null default 0 check(attempts between 0 and 3), lease_id uuid, lease_until bigint, claimed_revision int,
 delivered_at timestamptz, responded_at timestamptz, unique(plan_id,occurrence)
);
create table monitoring_private.observations(
 id uuid primary key default gen_random_uuid(), plan_id uuid not null references monitoring_private.plans on delete cascade,
 job_id uuid not null unique references monitoring_private.jobs on delete cascade, patient_id uuid not null, profile_id uuid not null,
 answers jsonb not null, status text not null check(status in ('completed','declined')), origin text not null default 'patient_reported' check(origin='patient_reported'),
 verification text not null default 'unverified' check(verification='unverified'), source_revision int not null, consent_revision int not null,
 recorded_at timestamptz not null default clock_timestamp()
);
create table monitoring_private.events(
 id bigint generated always as identity primary key, plan_id uuid not null references monitoring_private.plans on delete cascade,
 revision int not null, action text not null, actor uuid, recorded_at timestamptz not null default clock_timestamp()
);
create table monitoring_private.operations(
 plan_id uuid not null references monitoring_private.plans on delete cascade, operation_id uuid not null,
 actor uuid not null, fingerprint text not null, primary key(plan_id,operation_id)
);
create function monitoring_private.scope(p monitoring_private.plans) returns boolean language sql stable set search_path=pg_catalog as $$
 select ((care_private.kind()='patient' and p.patient_id=care_private.actor() and p.patient_session=(care_private.ctx()->>'session')::uuid)
 or (care_private.kind()='doctor' and p.doctor_id=care_private.actor() and p.doctor_session=(care_private.ctx()->>'session')::uuid))
 and monitoring_private.source_current(p.case_id,p.assignment_revision,p.source_id,p.source_revision,p.source_sha256);
$$;
do $$ declare t text; begin
 foreach t in array array['plans','sources','jobs','observations','events','operations'] loop
  execute format('alter table monitoring_private.%I enable row level security',t);
  execute format('alter table monitoring_private.%I force row level security',t);
  execute format('create policy local_owner on monitoring_private.%I to ezcare_monitoring_owner using(true) with check(true)',t);
 end loop;
end $$;
create policy own_plan on monitoring_private.plans to ezcare_care_runtime using(monitoring_private.scope(plans)) with check(monitoring_private.scope(plans));
create policy private_source on monitoring_private.sources to ezcare_care_runtime
 using(care_private.kind()='doctor' and exists(select 1 from monitoring_private.plans p where p.id=plan_id)) with check(care_private.kind()='doctor' and exists(select 1 from monitoring_private.plans p where p.id=plan_id));
do $$ declare t text; begin
 foreach t in array array['jobs','observations','events','operations'] loop
  execute format('create policy authorized_plan on monitoring_private.%I to ezcare_care_runtime using(exists(select 1 from monitoring_private.plans p where p.id=plan_id and (p.consented or %L<>%L))) with check(exists(select 1 from monitoring_private.plans p where p.id=plan_id and (p.consented or %L<>%L)))',t,t,'observations',t,'observations');
 end loop;
end $$;
create index due_jobs on monitoring_private.jobs(plan_id,due_at);

create function monitoring_private.worker(p jsonb) returns jsonb language plpgsql security definer set search_path=pg_catalog as $$
declare b jsonb:=p->'body'; ids uuid[]; pid uuid:=(b->>'plan_id')::uuid;
begin
 if p->>'action'='scan' then
  select array_agg(id) into ids from(select id from monitoring_private.plans where consented and state in ('scheduled','active') order by last_checked,id limit 4) s;
  update monitoring_private.plans set last_checked=clock_timestamp() where id=any(ids);
  return jsonb_build_object('ids',coalesce(to_jsonb(ids),'[]'));
 elsif p->>'action'='pause' then
  update monitoring_private.plans set state=case when ends_at+window_seconds<extract(epoch from clock_timestamp()) then 'expired' else 'paused' end,
   reason='authorization_unavailable',revision=revision+1 where id=pid and state in ('scheduled','active');
  update monitoring_private.jobs set state='pending',lease_id=null,lease_until=null where plan_id=pid and state='processing';
  return '{}';
 else raise insufficient_privilege; end if;
end $$;

create function monitoring_private.dispatch(p jsonb) returns jsonb language plpgsql security invoker set search_path=pg_catalog as $$
declare
 a uuid:=care_private.actor(); k text:=care_private.kind(); b jsonb:=p->'body'; op text:=p->>'action';
 pid uuid:=(b->>'plan_id')::uuid; oid uuid:=(b->>'operation_id')::uuid;
 v monitoring_private.plans; j monitoring_private.jobs; c care_private.cases; prior monitoring_private.operations;
 fp text:=encode(sha256(convert_to(p::text,'UTF8')),'hex'); stamp bigint:=floor(extract(epoch from clock_timestamp()));
 s jsonb; d jsonb; ar int; t bigint; n int:=0; action_name text; target jsonb;
begin
 if a is null or k not in ('doctor','patient') then raise insufficient_privilege; end if;
 perform pg_advisory_xact_lock(hashtextextended(coalesce(pid::text,b->>'case_id',a::text),611));
 if op='list' then
  return jsonb_build_object('plans',coalesce((select jsonb_agg(to_jsonb(x)-'patient_session'-'doctor_session'-'request_sha256'-'source_id'-'source_revision'-'source_sha256'-'appointment_binding'-'last_checked') from(select * from monitoring_private.plans order by created_at desc limit 16) x),'[]'));
 end if;
 if op='create' then
  if k<>'doctor' or b->>'confirmed' is distinct from 'true' then raise insufficient_privilege; end if;
  pid:=oid; target:=b->'target'; s:=b->'schedule';
  select * into v from monitoring_private.plans where id=pid;
  if v.id is not null then
   if v.request_sha256 is distinct from b->>'request_sha256' then raise serialization_failure; end if;
  else
   select * into c from care_private.cases where id=(b->>'case_id')::uuid;
   if c.doctor_id is distinct from a or not care_private.review_access(c.id,c.revision,true)
   or not monitoring_private.source_current(c.id,c.revision,(target->>'prescription_id')::uuid,(target->>'release_revision')::int,target->>'artifact_sha256')
   or (target->>'assignment_revision')::int<>c.revision or (target->>'patient_profile')::uuid<>c.patient_profile
   or (b->>'patient_session')::uuid is null then raise insufficient_privilege; end if;
   if (select count(*) from monitoring_private.plans where case_id=c.id)>=4 then raise check_violation; end if;
   t:=extract(epoch from (s->>'starts_at')::timestamptz)::bigint;
   if t<stamp-60 or t>stamp+604800 or (s->>'frequency_minutes')::int not between 1 and 10080
   or (s->>'duration_minutes')::int not between 1 and 43200 or (s->>'response_window_minutes')::int not between 1 and 1440
   or s->>'timezone' not in ('Asia/Kolkata','UTC') then raise check_violation; end if;
   if encode(sha256(convert_to(b->>'canonical_plan','UTF8')),'hex') is distinct from b->>'plan_sha256' then raise check_violation; end if;
   insert into monitoring_private.plans(id,case_id,assignment_revision,patient_id,profile_id,doctor_id,patient_session,doctor_session,schedule,plan_sha256,source_id,source_revision,source_sha256,auth_until,ends_at,window_seconds,request_sha256)
    values(pid,c.id,c.revision,c.patient_id,c.patient_profile,a,(b->>'patient_session')::uuid,(care_private.ctx()->>'session')::uuid,s,b->>'plan_sha256',
    (target->>'prescription_id')::uuid,(target->>'release_revision')::int,target->>'artifact_sha256',least((b->>'auth_until')::bigint,extract(epoch from c.access_expires)::bigint,(care_private.ctx()->>'expires')::bigint),
    t+(s->>'duration_minutes')::int*60,(s->>'response_window_minutes')::int*60,b->>'request_sha256') returning * into v;
   insert into monitoring_private.sources values(pid,target);
   for ar in 0..(((s->>'duration_minutes')::int-1)/(s->>'frequency_minutes')::int) loop
    n:=n+1; if n>16 then raise check_violation; end if;
    insert into monitoring_private.jobs(plan_id,occurrence,due_at) values(pid,ar,t+ar*(s->>'frequency_minutes')::int*60);
   end loop;
  end if;
 else
  select * into v from monitoring_private.plans where id=pid for update;
  if v.id is null then raise insufficient_privilege; end if;
  if op='source' then
   if k<>'doctor' then raise insufficient_privilege; end if;
   return (select target from monitoring_private.sources where plan_id=pid);
  end if;
  if oid is not null then
   select * into prior from monitoring_private.operations where plan_id=pid and operation_id=oid;
   if prior.plan_id is not null then
    if prior.actor<>a or prior.fingerprint<>fp then raise serialization_failure; end if;
    op:='state';
   end if;
  end if;
  if op='decision' then
   if b->>'confirmed' is distinct from 'true' or v.revision<>(b->>'expected_revision')::int or v.plan_sha256 is distinct from b->>'plan_sha256' then raise serialization_failure; end if;
   action_name:=b->>'action';
   if v.state in ('cancelled','completed','expired') then raise serialization_failure; end if;
   if action_name in ('consent','revoke','preferences') and k<>'patient' then raise insufficient_privilege; end if;
   if action_name='complete' and k<>'doctor' then raise insufficient_privilege; end if;
   if action_name='consent' then
    if v.consented then raise serialization_failure; end if;
    update monitoring_private.plans set consented=true,consent_revision=consent_revision+1,in_app_reminders=(b->>'in_app_reminders')::boolean,
     appointment_binding=b->'appointment_target',revision=revision+1 where id=pid returning * into v;
   elsif action_name='revoke' then
    delete from monitoring_private.observations where plan_id=pid;
    update monitoring_private.plans set consented=false,consent_revision=consent_revision+1,state='cancelled',in_app_reminders=false,revision=revision+1,reason='consent_revoked' where id=pid returning * into v;
    update monitoring_private.jobs set state='cancelled',delivered_at=null,lease_id=null where plan_id=pid;
   elsif action_name='preferences' then
    update monitoring_private.plans set in_app_reminders=(b->>'in_app_reminders')::boolean,revision=revision+1 where id=pid returning * into v;
   elsif action_name in ('pause','resume','cancel','complete') then
    if not v.consented or (action_name='resume' and v.state<>'paused') then raise serialization_failure; end if;
    update monitoring_private.plans set state=case action_name when 'pause' then 'paused' when 'resume' then 'active' when 'cancel' then 'cancelled' else 'completed' end,
     reason=case when action_name='pause' then 'user_paused' else null end,revision=revision+1 where id=pid returning * into v;
    update monitoring_private.jobs set state=case when action_name in ('cancel','complete') then 'cancelled' else 'pending' end,lease_id=null,lease_until=null where plan_id=pid and state in ('pending','processing');
   else raise check_violation; end if;
   insert into monitoring_private.events(plan_id,revision,action,actor) values(pid,v.revision,action_name,a);
  elsif op in ('claim','deliver','checkin') then
   if not v.consented or v.auth_until<=stamp or v.state not in ('scheduled','active') then raise insufficient_privilege; end if;
   if op='claim' then
    update monitoring_private.jobs set state='missed',responded_at=clock_timestamp(),lease_id=null where plan_id=pid and state in ('pending','processing','delivered','suppressed') and due_at+v.window_seconds<stamp;
    update monitoring_private.jobs set state='failed',lease_id=null where plan_id=pid and state='processing' and lease_until<stamp and attempts>=3;
    select * into j from monitoring_private.jobs where plan_id=pid and due_at<=stamp and due_at+v.window_seconds>=stamp
     and (state='pending' or (state='processing' and lease_until<stamp and attempts<3)) order by due_at limit 1 for update skip locked;
    if j.id is not null then
     update monitoring_private.jobs set state='processing',attempts=attempts+1,lease_id=(b->>'lease_id')::uuid,lease_until=stamp+30,claimed_revision=v.revision where id=j.id returning * into j;
     update monitoring_private.plans set state='active' where id=pid returning * into v;
    end if;
    if not exists(select 1 from monitoring_private.jobs where plan_id=pid and state in ('pending','processing','delivered','suppressed')) then
     update monitoring_private.plans set state=case when ends_at+window_seconds<stamp then 'expired' else 'completed' end,revision=revision+1 where id=pid returning * into v;
    end if;
    return jsonb_build_object('job',case when j.id is null then null else to_jsonb(j) end,'revision',v.revision);
   elsif op='deliver' then
    select * into j from monitoring_private.jobs where id=(b->>'job_id')::uuid and plan_id=pid for update;
    if j.state<>'processing' or j.lease_id is distinct from (b->>'lease_id')::uuid or j.lease_until<stamp or j.claimed_revision<>v.revision or j.due_at+v.window_seconds<stamp then raise serialization_failure; end if;
    update monitoring_private.jobs set state=case when v.in_app_reminders then 'delivered' else 'suppressed' end,delivered_at=case when v.in_app_reminders then clock_timestamp() else null end,lease_id=null where id=j.id;
    insert into monitoring_private.events(plan_id,revision,action) values(pid,v.revision,case when v.in_app_reminders then 'simulated_reminder' else 'notification_suppressed' end);
   else
    if k<>'patient' or v.revision<>(b->>'expected_revision')::int then raise insufficient_privilege; end if;
    select * into j from monitoring_private.jobs where id=(b->>'job_id')::uuid and plan_id=pid for update;
    if j.id is null or j.state not in ('delivered','suppressed') or j.due_at+v.window_seconds<stamp then raise serialization_failure; end if;
    if b->>'status' not in ('completed','declined') or jsonb_typeof(b->'answers')<>'object' then raise check_violation; end if;
    insert into monitoring_private.observations(plan_id,job_id,patient_id,profile_id,answers,status,source_revision,consent_revision)
     values(pid,j.id,a,v.profile_id,b->'answers',b->>'status',v.revision,v.consent_revision);
    update monitoring_private.jobs set state=b->>'status',responded_at=clock_timestamp() where id=j.id;
    insert into monitoring_private.events(plan_id,revision,action,actor) values(pid,v.revision,'checkin_'||(b->>'status'),a);
    if not exists(select 1 from monitoring_private.jobs where plan_id=pid and state in ('pending','processing','delivered','suppressed')) then
     update monitoring_private.plans set state='completed',revision=revision+1 where id=pid returning * into v;
    end if;
   end if;
  elsif op<>'state' then raise insufficient_privilege; end if;
 end if;
 if oid is not null and prior.plan_id is null and op<>'create' then insert into monitoring_private.operations values(pid,oid,a,fp); end if;
 return jsonb_build_object('plan',to_jsonb(v)-'patient_session'-'doctor_session'-'request_sha256'-'source_id'-'source_revision'-'source_sha256'-'last_checked',
 'jobs',coalesce((select jsonb_agg(to_jsonb(x)-'lease_id'-'lease_until'-'claimed_revision' order by due_at) from monitoring_private.jobs x where plan_id=pid),'[]'),
 'observations',coalesce((select jsonb_agg(to_jsonb(x) order by recorded_at) from monitoring_private.observations x where plan_id=pid),'[]'));
end $$;
reset role;
grant usage on schema monitoring_private to ezcare_care_runtime,ezcare_monitoring_worker;
grant execute on function monitoring_private.source_current,monitoring_private.scope,monitoring_private.dispatch to ezcare_care_runtime;
grant execute on function monitoring_private.worker to ezcare_monitoring_worker;
grant select,insert,update,delete on all tables in schema monitoring_private to ezcare_care_runtime;
grant usage on all sequences in schema monitoring_private to ezcare_care_runtime;
