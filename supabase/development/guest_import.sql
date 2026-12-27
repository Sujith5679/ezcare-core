set local role ezcare_schema_owner;
create table app_private.guest_imports (
    account_id uuid not null references app_private.accounts(id) on delete cascade,
    entry_id uuid not null,
    item jsonb not null check (pg_column_size(item) <= 3700),
    imported_at timestamptz not null default clock_timestamp(),
    primary key (account_id, entry_id)
);
alter table app_private.guest_imports enable row level security;
alter table app_private.guest_imports force row level security;
grant select, insert, delete on app_private.guest_imports to ezcare_patient_ops;
create policy guest_archive_self on app_private.guest_imports to ezcare_patient_ops
    using (account_id=app_private.current_actor('patient'))
    with check (account_id=app_private.current_actor('patient'));
grant usage, create on schema app_api to ezcare_patient_ops;
reset role;

set local role ezcare_patient_ops;
create function app_api.guest_import(p_action text, p_entries jsonb default '[]', p_confirmed boolean default false, p_id uuid default null)
returns jsonb language plpgsql volatile security definer set search_path=pg_catalog as $$
declare
    actor uuid := app_private.current_actor('patient');
    item jsonb;
    count_inserted integer := 0;
    inserted integer;
begin
    if p_action='read' then
        return jsonb_build_object('entries',(
            select coalesce(jsonb_agg(row.item order by row.imported_at desc), '[]'::jsonb)
            from (select stored.item, imported_at from app_private.guest_imports stored
                  where account_id=actor order by imported_at desc limit 150) row));
    end if;
    if p_action='delete' and p_id is not null then
        delete from app_private.guest_imports where account_id=actor and entry_id=p_id;
        return jsonb_build_object('removed',found);
    end if;
    if p_action<>'write' or p_confirmed is not true or jsonb_typeof(p_entries) is distinct from 'array' then
        raise exception 'Confirmed import required' using errcode='22023';
    end if;
    if jsonb_array_length(p_entries) not between 1 and 12 or pg_column_size(p_entries)>16000 then
        raise exception 'Transfer batch size exceeded' using errcode='22023';
    end if;
    perform pg_advisory_xact_lock(310, hashtext(actor::text));
    for item in select value from jsonb_array_elements(p_entries) loop
        if jsonb_typeof(item) is distinct from 'object'
            or not (item ?& array['id','kind','title','value','at','note'])
            or item - array['id','kind','title','value','at','note'] <> '{}'::jsonb
            or (item->>'kind') not in ('measurement','journal','reminder','conversation','preference')
            or exists (select 1 from jsonb_each(item) field where jsonb_typeof(field.value) <> 'string')
            or length(item->>'title') not between 1 and 400
            or length(item->>'value') not between 1 and 2800
            or length(item->>'note')>900
            or (item->>'at') !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}([Tt][0-9:.]+[Zz])?$'
            or pg_column_size(item)>3700 then
            raise exception 'Invalid personal archive entry' using errcode='22023';
        end if;
        insert into app_private.guest_imports(account_id,entry_id,item)
            values(actor,(item->>'id')::uuid,item) on conflict do nothing;
        get diagnostics inserted = row_count;
        count_inserted := count_inserted + inserted;
    end loop;
    if (select count(*) from app_private.guest_imports where account_id=actor)>150 then
        raise exception 'Personal archive capacity reached' using errcode='22023';
    end if;
    return jsonb_build_object('imported',count_inserted,'existing',jsonb_array_length(p_entries)-count_inserted);
end;
$$;
revoke all on function app_api.guest_import(text,jsonb,boolean,uuid) from public, anon, service_role, authenticator;
grant execute on function app_api.guest_import(text,jsonb,boolean,uuid) to authenticated;
reset role;

set local role ezcare_schema_owner;
revoke usage, create on schema app_api from ezcare_patient_ops;
reset role;
