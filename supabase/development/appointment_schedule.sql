-- Local practice reservations. No clinical encounter or external action.
set local role ezcare_schema_owner;
create table app_private.schedule_directory (
    doctor uuid primary key references app_private.accounts(id),
    public_id uuid not null unique default gen_random_uuid(),
    published boolean not null default false
);
create table app_private.schedule_slots (
    id uuid primary key default gen_random_uuid(),
    doctor uuid not null references app_private.schedule_directory(doctor),
    starts_at timestamptz not null,
    ends_at timestamptz not null,
    withdrawn boolean not null default false,
    check (ends_at >= starts_at + interval '15 minutes' and ends_at <= starts_at + interval '2 hours')
);
create index schedule_slots_doctor_time on app_private.schedule_slots(doctor,starts_at);
create table app_private.schedule_bookings (
    id uuid primary key default gen_random_uuid(),
    patient uuid not null references app_private.accounts(id),
    slot uuid not null references app_private.schedule_slots(id),
    state text not null default 'booked' check (state in ('booked','cancelled')),
    revision int not null default 1 check (revision > 0)
);
create unique index schedule_one_active_booking on app_private.schedule_bookings(slot) where state='booked';
create index schedule_patient_bookings on app_private.schedule_bookings(patient);
create table app_private.schedule_events (
    actor uuid not null references app_private.accounts(id),
    operation uuid not null,
    action text not null,
    fingerprint text not null,
    recorded_at timestamptz not null default clock_timestamp(),
    primary key(actor,operation)
);

do $$
declare rel text;
begin
    foreach rel in array array['schedule_directory','schedule_slots','schedule_bookings','schedule_events'] loop
        execute format('alter table app_private.%I enable row level security',rel);
        execute format('alter table app_private.%I force row level security',rel);
        execute format('create policy schedule_rpc_owner on app_private.%I to ezcare_schema_owner using (true) with check (true)',rel);
    end loop;
end $$;
create policy scheduling_active_doctor on app_private.accounts for select to ezcare_schema_owner
    using (role='doctor' and status='active');

create function app_api.appointment_schedule(p_role text, p_action text, p_body jsonb default '{}')
returns jsonb language plpgsql volatile security definer set search_path=pg_catalog as $$
declare
    actor uuid;
    slot_id uuid := (p_body->>'slot')::uuid;
    booking_id uuid := (p_body->>'booking')::uuid;
    operation_id uuid := (p_body->>'operation')::uuid;
    starts timestamptz := (p_body->>'starts_at')::timestamptz;
    ends timestamptz := (p_body->>'ends_at')::timestamptz;
    target app_private.schedule_slots;
    booked app_private.schedule_bookings;
    previous app_private.schedule_slots;
    prior text;
    fingerprint text := encode(sha256(convert_to(p_action||':'||p_body::text,'UTF8')),'hex');
begin
    if p_role not in ('patient','doctor') or p_role is null then raise insufficient_privilege; end if;
    actor := app_private.current_actor(p_role, p_role='doctor' and p_action<>'read');
    if p_action='read' then
        return jsonb_build_object('simulated',true,
            'slots',coalesce((select jsonb_agg(to_jsonb(s) order by s.starts_at) from (
                select slot.id,slot.starts_at,slot.ends_at,provider.public_id as doctor,
                    credential.details->>'full_name' as doctor_name,
                    credential.details->>'specialization' as specialty,
                    exists(select 1 from app_private.schedule_bookings b where b.slot=slot.id and b.state='booked') as reserved
                from app_private.schedule_slots slot
                join app_private.schedule_directory provider on provider.doctor=slot.doctor
                join app_private.accounts account on account.id=slot.doctor and account.role='doctor' and account.status='active'
                join app_private.doctor_credentials credential on credential.applicant=slot.doctor
                where not slot.withdrawn and slot.starts_at>now()
                    and credential.status='verified' and credential.reverify_at>now()
                    and ((p_role='doctor' and slot.doctor=actor) or
                        (p_role='patient' and provider.published and not exists (
                            select 1 from app_private.schedule_bookings b where b.slot=slot.id and b.state='booked')))
                order by slot.starts_at,slot.id limit 100
            ) s),'[]'::jsonb),
            'bookings',coalesce((select jsonb_agg(to_jsonb(b) order by b.starts_at desc) from (
                select original.id,original.revision,original.state,slot.id as slot,
                    slot.starts_at,slot.ends_at,provider.public_id as doctor,
                    case when credential.status='verified' and credential.reverify_at>now()
                        and account.id is not null then credential.details->>'full_name' end as doctor_name
                from app_private.schedule_bookings original
                join app_private.schedule_slots slot on slot.id=original.slot
                join app_private.schedule_directory provider on provider.doctor=slot.doctor
                left join app_private.doctor_credentials credential on credential.applicant=slot.doctor
                left join app_private.accounts account on account.id=slot.doctor and account.role='doctor' and account.status='active'
                where (p_role='doctor' and slot.doctor=actor) or (p_role='patient' and original.patient=actor)
                order by slot.starts_at desc,original.id limit 100
            ) b),'[]'::jsonb),
            'published',coalesce((select published from app_private.schedule_directory where doctor=actor),false));
    end if;
    if p_body->>'confirmed' is distinct from 'true' or operation_id is null
        or pg_column_size(p_body)>1400 then raise invalid_parameter_value; end if;
    perform pg_advisory_xact_lock(hashtextextended('schedule-actor:'||actor::text,0));
    select event.fingerprint into prior from app_private.schedule_events event
        where event.actor=actor and event.operation=operation_id;
    if prior is not null then
        if prior<>fingerprint then raise sqlstate 'PT409'; end if;
        return jsonb_build_object('simulated',true,'confirmed',true);
    end if;

    if p_role='doctor' and p_action in ('publish','add_slot','withdraw_slot') then
        perform pg_advisory_xact_lock(hashtextextended('schedule-doctor:'||actor::text,0));
        insert into app_private.schedule_directory(doctor) values(actor) on conflict do nothing;
        if p_action='publish' then
            if jsonb_typeof(p_body->'published') is distinct from 'boolean' then raise invalid_parameter_value; end if;
            update app_private.schedule_directory set published=(p_body->>'published')::boolean where doctor=actor;
        elsif p_action='add_slot' then
            if starts is null or ends is null or not isfinite(starts) or not isfinite(ends)
                or starts<=now() or starts>now()+interval '180 days'
                or ends<starts+interval '15 minutes' or ends>starts+interval '2 hours' then raise invalid_parameter_value; end if;
            if exists(select 1 from app_private.schedule_slots s where s.doctor=actor and not s.withdrawn
                and s.starts_at<ends and s.ends_at>starts) then raise sqlstate 'PT409'; end if;
            if (select count(*) from app_private.schedule_slots s where s.doctor=actor and s.starts_at>now() and not s.withdrawn)>=100
                then raise sqlstate 'PT429'; end if;
            insert into app_private.schedule_slots(doctor,starts_at,ends_at) values(actor,starts,ends);
        else
            update app_private.schedule_slots s set withdrawn=true where s.id=slot_id and s.doctor=actor
                and s.starts_at>now() and not s.withdrawn and not exists (
                    select 1 from app_private.schedule_bookings b where b.slot=s.id and b.state='booked');
            if not found then raise sqlstate 'PT409'; end if;
        end if;
    elsif p_action in ('book','reschedule','cancel') and (p_role='patient' or p_action='cancel') then
        if p_action in ('reschedule','cancel') then
            select b.* into booked from app_private.schedule_bookings b join app_private.schedule_slots s on s.id=b.slot
                where b.id=booking_id and ((p_role='patient' and b.patient=actor) or (p_role='doctor' and s.doctor=actor));
            if not found then raise insufficient_privilege; end if;
            select * into strict previous from app_private.schedule_slots where id=booked.slot;
            if booked.state<>'booked' or booked.revision is distinct from (p_body->>'revision')::int
                or previous.starts_at<=now() then raise sqlstate 'PT409'; end if;
        end if;
        if p_action='cancel' then
            perform pg_advisory_xact_lock(hashtextextended('schedule-doctor:'||previous.doctor::text,0));
            update app_private.schedule_bookings b set state='cancelled',revision=b.revision+1
                where b.id=booked.id and b.revision=booked.revision;
            if not found then raise sqlstate 'PT409'; end if;
        else
            select * into target from app_private.schedule_slots where id=slot_id;
            if not found then raise sqlstate 'PT409'; end if;
            if p_action='reschedule' and (target.doctor<>previous.doctor or target.id=previous.id)
                then raise invalid_parameter_value; end if;
            perform pg_advisory_xact_lock(hashtextextended('schedule-doctor:'||target.doctor::text,0));
            select * into strict target from app_private.schedule_slots where id=slot_id;
            if target.withdrawn or target.starts_at<=now()
                or not app_private.doctor_credential_current(target.doctor)
                or not exists (select 1 from app_private.accounts a where a.id=target.doctor and a.status='active' and a.role='doctor')
                or not exists (select 1 from app_private.schedule_directory d where d.doctor=target.doctor and d.published)
                or exists (select 1 from app_private.schedule_bookings b join app_private.schedule_slots s on s.id=b.slot
                    where b.state='booked' and (b.slot=target.id or (b.patient=actor
                    and b.id is distinct from booked.id and s.starts_at<target.ends_at and s.ends_at>target.starts_at)))
                then raise sqlstate 'PT409'; end if;
            if p_action='book' then
                insert into app_private.schedule_bookings(patient,slot) values(actor,target.id);
            else
                update app_private.schedule_bookings b set slot=target.id,revision=b.revision+1
                    where b.id=booked.id and b.revision=booked.revision;
                if not found then raise sqlstate 'PT409'; end if;
            end if;
        end if;
    else
        raise insufficient_privilege;
    end if;
    insert into app_private.schedule_events(actor,operation,action,fingerprint) values(actor,operation_id,p_action,fingerprint);
    return jsonb_build_object('simulated',true,'confirmed',true);
end $$;
revoke all on function app_api.appointment_schedule(text,text,jsonb) from public,anon,service_role,authenticator;
grant execute on function app_api.appointment_schedule(text,text,jsonb) to authenticated;
reset role;
