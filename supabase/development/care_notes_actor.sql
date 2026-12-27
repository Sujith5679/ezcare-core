-- Exact post-install correction for the role/column ambiguity in case_note v1.
set local role ezcare_care_owner;
do $$ declare
    routine text := pg_catalog.pg_get_functiondef('care_private.case_note(jsonb)'::regprocedure);
    before text := 'e.actor=actor';
    after text := 'e.actor=care_private.actor()';
begin
    if (length(routine)-length(replace(routine,before,''))) <> length(before) then
        raise exception 'Unexpected case note routine version';
    end if;
    execute replace(routine,before,after);
end $$;
reset role;
