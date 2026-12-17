-- Additive synthetic reporting/alert ledger. Never apply to Auth/application/knowledge DBs.
do $$ begin if current_database()<>'ezcare_clinical_synthetic' then raise exception 'Isolated database required'; end if; end $$;
set local role ezcare_monitoring_owner;
create table monitoring_private.recovery_assessments(
 plan_id uuid primary key references monitoring_private.plans on delete cascade,
 source_sha256 text not null, content jsonb not null, recorded_at timestamptz not null default clock_timestamp()
);
create table monitoring_private.recovery_alerts(
 id uuid primary key default gen_random_uuid(), plan_id uuid not null references monitoring_private.plans on delete cascade,
 kind text not null check(kind in ('worsening','potential_side_effects','repeated_missed','unresolved_concern')),
 revision int not null default 1, state text not null default 'pending' check(state in ('pending','acknowledged','under_review','resolved')),
 basis_sha256 text not null, source_sha256 text not null, finding jsonb not null,
 created_at timestamptz not null default clock_timestamp(),updated_at timestamptz not null default clock_timestamp(),
 unique(plan_id,kind)
);
create table monitoring_private.recovery_events(
 id bigint generated always as identity primary key, alert_id uuid not null references monitoring_private.recovery_alerts on delete cascade,
 plan_id uuid not null references monitoring_private.plans on delete cascade, revision int not null, state text not null,
 actor uuid, source_sha256 text not null, operation_id uuid, fingerprint text, recorded_at timestamptz not null default clock_timestamp(),
 unique(plan_id,operation_id)
);
create table monitoring_private.recovery_dirty(plan_id uuid primary key references monitoring_private.plans on delete cascade,changed_at timestamptz not null default clock_timestamp());
create function monitoring_private.recovery_source(pid uuid) returns jsonb language sql stable security invoker set search_path=pg_catalog as $$
 select jsonb_build_object('plan',jsonb_build_object('id',p.id,'revision',p.revision,'consent_revision',p.consent_revision,'plan_sha256',p.plan_sha256,'case_id',p.case_id,'profile_id',p.profile_id),
 'jobs',coalesce((select jsonb_agg(jsonb_build_object('id',j.id,'occurrence',j.occurrence,'due_at',j.due_at,'state',j.state,'responded_at',j.responded_at,'missed_at',j.missed_at) order by j.due_at,j.occurrence) from monitoring_private.jobs j where j.plan_id=p.id),'[]'),
 'observations',coalesce((select jsonb_agg(to_jsonb(o) order by o.recorded_at,o.id) from monitoring_private.observations o where o.plan_id=p.id),'[]'))
 from monitoring_private.plans p where p.id=pid and p.consented and p.auth_until>extract(epoch from clock_timestamp());
$$;
create function monitoring_private.recovery_hash(pid uuid) returns text language sql stable security invoker set search_path=pg_catalog as $$
 select encode(sha256(convert_to(monitoring_private.recovery_source(pid)::text,'UTF8')),'hex');
$$;
create function monitoring_private.recovery_doctor(pid uuid) returns boolean language sql stable security invoker set search_path=pg_catalog as $$
 select care_private.kind()='doctor' and exists(select 1 from monitoring_private.plans p where p.id=pid and p.doctor_id=care_private.actor() and p.consented and p.auth_until>extract(epoch from clock_timestamp()));
$$;
do $$ declare t text; begin
 foreach t in array array['recovery_assessments','recovery_alerts','recovery_events','recovery_dirty'] loop
  execute format('alter table monitoring_private.%I enable row level security',t);
  execute format('alter table monitoring_private.%I force row level security',t);
  execute format('create policy owner_scope on monitoring_private.%I to ezcare_monitoring_owner using(true) with check(true)',t);
 end loop;
end $$;
create policy private_assessment on monitoring_private.recovery_assessments to ezcare_care_runtime
 using(monitoring_private.recovery_doctor(plan_id))
 with check(monitoring_private.recovery_doctor(plan_id) and source_sha256=monitoring_private.recovery_hash(plan_id));
-- Updates can replace an old snapshot but stale reads remain forbidden.
create policy assessment_update on monitoring_private.recovery_assessments for update to ezcare_care_runtime
 using(monitoring_private.recovery_doctor(plan_id)) with check(monitoring_private.recovery_doctor(plan_id) and source_sha256=monitoring_private.recovery_hash(plan_id));
create policy private_alert on monitoring_private.recovery_alerts to ezcare_care_runtime
 using(monitoring_private.recovery_doctor(plan_id)) with check(monitoring_private.recovery_doctor(plan_id));
create policy private_event on monitoring_private.recovery_events to ezcare_care_runtime
 using(monitoring_private.recovery_doctor(plan_id)) with check(monitoring_private.recovery_doctor(plan_id));

create function monitoring_private.recovery_changed() returns trigger language plpgsql security definer set search_path=pg_catalog as $$
declare pid uuid; begin
 if tg_table_name='plans' then pid:=new.id;
  if not new.consented then
   delete from monitoring_private.recovery_assessments where plan_id=pid;
   delete from monitoring_private.recovery_alerts where plan_id=pid;
  end if;
 else pid:=new.plan_id; end if;
 insert into monitoring_private.recovery_dirty(plan_id) values(pid) on conflict(plan_id) do update set changed_at=clock_timestamp();
 return new;
end $$;
create trigger recovery_observation after insert on monitoring_private.observations for each row execute function monitoring_private.recovery_changed();
create trigger recovery_job after update of state on monitoring_private.jobs for each row when(old.state is distinct from new.state) execute function monitoring_private.recovery_changed();
create trigger recovery_plan after update of revision,consented on monitoring_private.plans for each row execute function monitoring_private.recovery_changed();
create function monitoring_private.recovery_queue(p jsonb) returns jsonb language plpgsql security definer set search_path=pg_catalog as $$
declare ids uuid[]; begin
 if p->>'action'='scan' then
  select array_agg(plan_id) into ids from(select plan_id from monitoring_private.recovery_dirty order by changed_at limit 2) s;
  -- Claim by removing only opaque IDs. Concurrent changes reinsert a dirty item.
  delete from monitoring_private.recovery_dirty where plan_id=any(ids);
  return jsonb_build_object('ids',coalesce(to_jsonb(ids),'[]'));
 else raise insufficient_privilege; end if;
end $$;

create function monitoring_private.recovery_dispatch(p jsonb) returns jsonb language plpgsql security invoker set search_path=pg_catalog as $$
declare b jsonb:=p->'body'; op text:=p->>'action'; pid uuid:=(b->>'plan_id')::uuid;
 v monitoring_private.plans; a monitoring_private.recovery_alerts; prior monitoring_private.recovery_events;
 source jsonb; sha text; f jsonb; next_state text; old_state text; fp text:=encode(sha256(convert_to(p::text,'UTF8')),'hex');
begin
 if not monitoring_private.recovery_doctor(pid) then raise insufficient_privilege; end if;
 perform pg_advisory_xact_lock(hashtextextended(pid::text,611));
 select * into v from monitoring_private.plans where id=pid for update;
 source:=monitoring_private.recovery_source(pid); sha:=monitoring_private.recovery_hash(pid);
 if source is null or not v.consented then raise insufficient_privilege; end if;
 if op='source' then return jsonb_build_object('input',source,'source_sha256',sha,'current',(select source_sha256 from monitoring_private.recovery_assessments where plan_id=pid)); end if;
 if b->>'source_sha256' is distinct from sha then raise serialization_failure; end if;
 if op='sync' then
  if b->'content'->>'rule_version'<>'synthetic-monitoring-rules.0.6.2.1' or b->'content'->>'clinical_recovery'<>'unknown'
   or b->'content'->>'treatment_changes_enabled'<>'false' or jsonb_array_length(b->'content'->'findings')>4 then raise check_violation; end if;
  -- DELETE/INSERT avoids a stale SELECT policy hiding the previous assessment head.
  delete from monitoring_private.recovery_assessments where plan_id=pid;
  insert into monitoring_private.recovery_assessments values(pid,sha,b->'content',clock_timestamp());
  for f in select value from jsonb_array_elements(b->'content'->'findings') loop
   select * into a from monitoring_private.recovery_alerts where plan_id=pid and kind=f->>'kind' for update;
   if a.id is null then
    insert into monitoring_private.recovery_alerts(plan_id,kind,basis_sha256,source_sha256,finding) values(pid,f->>'kind',f->>'basis_sha256',sha,f) returning * into a;
    insert into monitoring_private.recovery_events(alert_id,plan_id,revision,state,source_sha256) values(a.id,pid,a.revision,'pending',sha);
   elsif a.source_sha256<>sha then
    old_state:=a.state;
    update monitoring_private.recovery_alerts set revision=revision+1,state=case when basis_sha256<>f->>'basis_sha256' then 'pending' else state end,
     basis_sha256=f->>'basis_sha256',source_sha256=sha,finding=f,updated_at=clock_timestamp() where id=a.id returning * into a;
    insert into monitoring_private.recovery_events(alert_id,plan_id,revision,state,source_sha256) values(a.id,pid,a.revision,a.state,sha);
   end if;
  end loop;
  -- Existing unresolved alerts are retained; new improvement never resolves them.
  update monitoring_private.recovery_alerts set source_sha256=sha,revision=revision+1,updated_at=clock_timestamp() where plan_id=pid and source_sha256<>sha;
 elsif op='decision' then
  if b->>'confirmed' is distinct from 'true' or (b->>'operation_id')::uuid is null then raise check_violation; end if;
  select * into prior from monitoring_private.recovery_events where plan_id=pid and operation_id=(b->>'operation_id')::uuid;
  if prior.id is not null then
   if prior.actor<>care_private.actor() or prior.fingerprint<>fp then raise serialization_failure; end if;
  else
   select * into a from monitoring_private.recovery_alerts where id=(b->>'alert_id')::uuid and plan_id=pid for update;
   if a.id is null or a.revision<>(b->>'expected_revision')::int or a.source_sha256<>sha then raise serialization_failure; end if;
   next_state:=b->>'state';
   if not ((a.state='pending' and next_state='acknowledged') or (a.state='acknowledged' and next_state='under_review') or (a.state='under_review' and next_state='resolved')) then raise serialization_failure; end if;
   update monitoring_private.recovery_alerts set state=next_state,revision=revision+1,updated_at=clock_timestamp() where id=a.id returning * into a;
   insert into monitoring_private.recovery_events(alert_id,plan_id,revision,state,actor,source_sha256,operation_id,fingerprint)
    values(a.id,pid,a.revision,a.state,care_private.actor(),sha,(b->>'operation_id')::uuid,fp);
  end if;
 elsif op<>'state' then raise insufficient_privilege; end if;
 return jsonb_build_object('source_sha256',sha,'assessment',(select content from monitoring_private.recovery_assessments where plan_id=pid and source_sha256=sha),
  'alerts',coalesce((select jsonb_agg(to_jsonb(x) order by created_at,id) from monitoring_private.recovery_alerts x where plan_id=pid and source_sha256=sha),'[]'));
end $$;
reset role;
grant execute on function monitoring_private.recovery_source,monitoring_private.recovery_hash,monitoring_private.recovery_doctor,monitoring_private.recovery_dispatch to ezcare_care_runtime;
grant execute on function monitoring_private.recovery_queue to ezcare_monitoring_worker;
grant select,insert,update,delete on monitoring_private.recovery_assessments,monitoring_private.recovery_alerts,monitoring_private.recovery_events to ezcare_care_runtime;
grant usage on sequence monitoring_private.recovery_events_id_seq to ezcare_care_runtime;
