-- Saving another bounded model window must not discard already saved exchanges.
do $$ begin if current_database()<>'ezcare_clinical_synthetic' then raise exception 'Isolated database required'; end if; end $$;
set local role ezcare_history_owner;
create function history_private.merge_saved_turns() returns trigger language plpgsql set search_path=pg_catalog as $$
begin
 select coalesce(jsonb_agg(value order by first_position),'[]') into new.body from(
  select distinct on(value->>'id') value,min(ordinal) over(partition by value->>'id') first_position
  from jsonb_array_elements(old.body||new.body) with ordinality e(value,ordinal)
  order by value->>'id',ordinal desc
 ) saved;
 -- The existing 32-turn/80-kB constraint rejects overflow atomically.
 return new;
end $$;
create trigger merge_saved_turns before update of body on history_private.conversations
 for each row execute function history_private.merge_saved_turns();
reset role;
