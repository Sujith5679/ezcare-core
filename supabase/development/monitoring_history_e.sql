-- Patient-safe history, separate from authority to run an old clinical plan.
do $$ begin if current_database()<>'ezcare_clinical_synthetic' then raise exception 'Isolated database required'; end if; end $$;
alter table monitoring_private.plans add column family_revision int;
set local role ezcare_monitoring_owner;
create function monitoring_private.stamp_family_consent() returns trigger language plpgsql set search_path=pg_catalog as $$
begin
 if new.consented and care_private.kind()='patient' and new.patient_id=care_private.actor() then new.family_revision:=(care_private.ctx()->>'scope_revision')::int; end if;
 return new;
end $$;
create trigger retained_family_consent before insert or update of consented,consent_revision on monitoring_private.plans
 for each row execute function monitoring_private.stamp_family_consent();
reset role;
create role ezcare_monitoring_history nologin noinherit nobypassrls;
grant usage on schema care_private,monitoring_private,family_private to ezcare_monitoring_history;
grant execute on function care_private.actor(),care_private.kind(),care_private.ctx() to ezcare_monitoring_history;
grant execute on function family_private.lock_memory_scope() to ezcare_monitoring_history;
grant select(id,case_id,patient_id,profile_id,state,consented,consent_revision,family_revision,created_at) on monitoring_private.plans to ezcare_monitoring_history;
grant select(id,plan_id,patient_id,profile_id,answers,status,origin,verification,consent_revision,recorded_at) on monitoring_private.observations to ezcare_monitoring_history;
create policy patient_history on monitoring_private.plans for select to ezcare_monitoring_history
 using(care_private.kind()='patient' and patient_id=care_private.actor() and profile_id=(care_private.ctx()->>'profile')::uuid
 and consented and family_revision=(care_private.ctx()->>'scope_revision')::int);
create policy patient_history on monitoring_private.observations for select to ezcare_monitoring_history
 using(care_private.kind()='patient' and patient_id=care_private.actor() and profile_id=(care_private.ctx()->>'profile')::uuid
 and exists(select 1 from monitoring_private.plans p where p.id=plan_id and p.consent_revision=observations.consent_revision));
grant create on schema monitoring_private to ezcare_monitoring_history;
set local role ezcare_monitoring_history;
create function monitoring_private.patient_history(p jsonb) returns jsonb language plpgsql security definer set search_path=pg_catalog as $$
begin
 if care_private.actor() is null or care_private.kind()<>'patient' or p->>'action'<>'history' then raise insufficient_privilege; end if;
 perform set_config('ezcare.family_context',(care_private.ctx()||jsonb_build_object('family_revision',care_private.ctx()->'scope_revision'))::text,true);
 perform family_private.lock_memory_scope();
 return jsonb_build_object('historical_only',true,'execution_restored',false,
 'plans',coalesce((select jsonb_agg(jsonb_build_object('id',id,'case_id',case_id,'state',state,'created_at',created_at))
 from(select id,case_id,state,created_at from monitoring_private.plans order by created_at desc limit 16)s),'[]'),
 'observations',coalesce((select jsonb_agg(to_jsonb(s)) from(select id,plan_id,answers,status,origin,verification,recorded_at
 from monitoring_private.observations order by recorded_at desc limit 64)s),'[]'));
end $$;
revoke all on function monitoring_private.patient_history(jsonb) from public;
grant execute on function monitoring_private.patient_history(jsonb) to ezcare_care_runtime;
reset role;
revoke create on schema monitoring_private from ezcare_monitoring_history;
