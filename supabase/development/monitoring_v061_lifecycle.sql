-- Narrow additive corrections to this milestone's functions; retain all records.
do $$ begin if current_database()<>'ezcare_clinical_synthetic' then raise exception 'Isolated database required'; end if; end $$;
set local role ezcare_monitoring_owner;
do $$ declare definition text; original text; replacement text; begin
 select pg_get_functiondef('monitoring_private.dispatch(jsonb)'::regprocedure) into definition;
 original:='if v.state in (''cancelled'',''completed'',''expired'') then raise serialization_failure; end if;';
 replacement:='if v.state in (''cancelled'',''completed'',''expired'') and action_name<>''revoke'' then raise serialization_failure; end if;';
 if strpos(definition,original)=0 then raise exception 'Unexpected monitoring lifecycle version'; end if;
 execute replace(definition,original,replacement);
 select pg_get_functiondef('monitoring_private.worker(jsonb)'::regprocedure) into definition;
 original:='where consented and state in (''scheduled'',''active'') order by last_checked,id limit 4';
 replacement:='where consented and state in (''scheduled'',''active'') and (auth_until<=extract(epoch from clock_timestamp()) or exists(select 1 from monitoring_private.jobs j where j.plan_id=plans.id and ((j.state=''pending'' and j.due_at<=extract(epoch from clock_timestamp())) or (j.state=''processing'' and j.lease_until<extract(epoch from clock_timestamp())) or (j.state in (''delivered'',''suppressed'') and j.due_at+plans.window_seconds<extract(epoch from clock_timestamp()))))) order by last_checked,id limit 4';
 if strpos(definition,original)=0 then raise exception 'Unexpected monitoring worker version'; end if;
 execute replace(definition,original,replacement);
end $$;
reset role;
