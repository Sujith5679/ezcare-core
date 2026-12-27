-- Disambiguate the authenticated actor in the operation receipt lookup.
set local role ezcare_schema_owner;
do $$
declare
    original text := pg_get_functiondef('app_api.appointment_schedule(text,text,jsonb)'::regprocedure);
    before text := 'where event.actor=actor and event.operation=operation_id;';
    after text := 'where event.actor=app_private.current_actor(p_role) and event.operation=operation_id;';
begin
    if strpos(original,before)=0 then raise invalid_parameter_value; end if;
    execute replace(original,before,after);
end $$;
reset role;
