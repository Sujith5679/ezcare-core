-- Bounded terminal expiry is safe without renewed authorization; no record delivery.
do $$ begin if current_database()<>'ezcare_clinical_synthetic' then raise exception 'Isolated database required'; end if; end $$;
set local role ezcare_monitoring_owner;
alter table monitoring_private.jobs add column missed_at timestamptz;
do $$ declare definition text; original text; replacement text; begin
 select pg_get_functiondef('monitoring_private.dispatch(jsonb)'::regprocedure) into definition;
 original:='state=''missed'',responded_at=clock_timestamp(),lease_id=null';
 if strpos(definition,original)=0 then raise exception 'Unexpected missed-checkin version'; end if;
 execute replace(definition,original,'state=''missed'',missed_at=clock_timestamp(),lease_id=null');
 select pg_get_functiondef('monitoring_private.worker(jsonb)'::regprocedure) into definition;
 original:='if p->>''action''=''scan'' then';
 replacement:=original||' with due as(select id from monitoring_private.plans where state in (''scheduled'',''active'',''paused'') and ends_at+window_seconds<extract(epoch from clock_timestamp()) order by ends_at limit 4), expired as(update monitoring_private.plans set state=''expired'',reason=''schedule_expired'',revision=revision+1 where id in(select id from due) returning id) select array_agg(id) into ids from expired; update monitoring_private.jobs set state=''missed'',missed_at=clock_timestamp(),lease_id=null where plan_id=any(ids) and state in (''pending'',''processing'',''delivered'',''suppressed'');';
 if strpos(definition,original)=0 then raise exception 'Unexpected worker expiry version'; end if;
 execute replace(definition,original,replacement);
end $$;
reset role;
