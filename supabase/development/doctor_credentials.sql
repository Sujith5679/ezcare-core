-- Clean account onboarding only. No clinical data, permissions, or external lookups.
set local role ezcare_identity;
grant execute on function app_private.caller_id(), app_private.request_claims(),
    app_private.token_totp_at(jsonb), app_private.current_actor(text, boolean, boolean),
    app_private.valid_session(uuid, uuid, timestamptz, boolean, text, bigint, boolean)
to ezcare_schema_owner;
reset role;

set local role ezcare_schema_owner;
grant create on schema app_private to ezcare_identity, session_user;

create function app_private.credential_key(value text)
returns text language sql immutable strict set search_path = pg_catalog
return regexp_replace(lower(value), '[^[:alnum:]]', '', 'g');

create table app_private.doctor_credentials (
    applicant uuid primary key,
    details jsonb not null,
    status text not null check (status in (
        'pending', 'under_review', 'verified', 'rejected', 'suspended', 'unable_to_verify'
    )),
    revision int not null check (revision > 0),
    updated_at timestamptz not null default now(),
    reverify_at timestamptz,
    check ((status = 'verified') = (reverify_at is not null))
);
create unique index doctor_credential_verified_registration on app_private.doctor_credentials
    ((details->>'council'), (app_private.credential_key(details->>'number'))) where status = 'verified';
create unique index doctor_credential_verified_nmr on app_private.doctor_credentials
    ((app_private.credential_key(details->>'nmr_id')))
    where status = 'verified' and details->>'nmr_id' is not null;

create table app_private.doctor_credential_events (
    applicant uuid not null references app_private.doctor_credentials(applicant),
    revision int not null,
    actor uuid not null,
    status text not null,
    evidence jsonb not null,
    recorded_at timestamptz not null default clock_timestamp(),
    primary key (applicant, revision)
);
alter table app_private.doctor_credentials enable row level security;
alter table app_private.doctor_credentials force row level security;
alter table app_private.doctor_credential_events enable row level security;
alter table app_private.doctor_credential_events force row level security;
create policy credentials_internal on app_private.doctor_credentials to ezcare_schema_owner
    using (true) with check (true);
create policy credential_events_internal on app_private.doctor_credential_events
    to ezcare_schema_owner using (true) with check (true);

create function app_private.doctor_credential_current(subject uuid)
returns boolean language sql stable security definer set search_path=pg_catalog
return exists (select 1 from app_private.doctor_credentials c where c.applicant=subject
    and c.status='verified' and c.reverify_at > now());
revoke all on function app_private.doctor_credential_current(uuid) from public;
grant execute on function app_private.doctor_credential_current(uuid) to ezcare_identity;

create function app_api.doctor_credential_self(p_input jsonb)
returns jsonb language plpgsql volatile security definer set search_path=pg_catalog as $$
declare
    subject uuid := app_private.caller_id();
    claims jsonb := app_private.request_claims();
    entry app_private.doctor_credentials;
begin
    -- A doctor applicant has a real MFA session before having an application role.
    if not app_private.valid_session(subject, (claims->>'session_id')::uuid, null, true,
            claims->>'aal', app_private.token_totp_at(claims), true) then
        raise insufficient_privilege;
    end if;
    perform pg_advisory_xact_lock(hashtextextended(subject::text, 627));
    select * into entry from app_private.doctor_credentials where applicant=subject for update;
    if p_input is not null then
        if coalesce(entry.revision,0) is distinct from (p_input->>'revision')::int
            or entry.status in ('under_review','suspended')
            or app_private.doctor_credential_current(subject) then
            raise exception 'Credential revision or state changed' using errcode='PT409';
        end if;
        if pg_column_size(p_input)>2500 or coalesce(p_input->>'full_name','')=''
            or coalesce(p_input->>'council','')='' or coalesce(p_input->>'number','')='' then
            raise exception 'Invalid application' using errcode='22023';
        end if;
        insert into app_private.doctor_credentials(applicant,details,status,revision)
        values(subject,p_input-'revision','pending',coalesce(entry.revision,0)+1)
        on conflict (applicant) do update set details=excluded.details,status='pending',
            revision=excluded.revision,updated_at=clock_timestamp(),reverify_at=null
        returning * into entry;
        insert into app_private.doctor_credential_events(applicant,revision,actor,status,evidence)
        values(subject,entry.revision,subject,'pending',entry.details);
    end if;
    return jsonb_build_object('application',case when entry.applicant is null then null else to_jsonb(entry) end,
        'current',app_private.doctor_credential_current(subject));
end;
$$;

create function app_api.doctor_credential_queue(p_after uuid)
returns jsonb language plpgsql stable security definer set search_path=pg_catalog as $$
begin
    perform app_private.current_actor('admin');
    return jsonb_build_object('applications',(
        select coalesce(jsonb_agg(to_jsonb(entry) order by entry.applicant),'[]')
        from (
            select c.*, app_private.doctor_credential_current(c.applicant) as current, exists (
                select 1 from app_private.doctor_credentials other where other.applicant<>c.applicant and (
                    (other.details->>'council' = c.details->>'council'
                     and app_private.credential_key(other.details->>'number') = app_private.credential_key(c.details->>'number'))
                    or app_private.credential_key(other.details->>'nmr_id') = app_private.credential_key(c.details->>'nmr_id')
                )
            ) as duplicate
            from app_private.doctor_credentials c where p_after is null or c.applicant>p_after
            order by c.applicant limit 26
        ) entry
    ));
end;
$$;

create function app_api.doctor_credential_review(p_target uuid,p_input jsonb)
returns jsonb language plpgsql volatile security definer set search_path=pg_catalog as $$
declare
    reviewer uuid := app_private.current_actor('admin',true);
    entry app_private.doctor_credentials;
    decision text := p_input->>'decision';
    source_url text := case p_input->>'source'
        when 'nmr' then 'https://nmr.nmc.org.in/search-doctor'
        when 'imr' then 'https://nmc.org.in/information-desk/indian-medical-register'
    end;
begin
    if p_target=reviewer then raise insufficient_privilege; end if;
    select * into entry from app_private.doctor_credentials where applicant=p_target for update;
    if not found or entry.revision is distinct from (p_input->>'revision')::int then
        raise exception 'Credential revision changed' using errcode='PT409';
    end if;
    if (decision='under_review' and entry.status='under_review')
        or (decision not in ('under_review','suspended') and entry.status<>'under_review')
        or (decision='suspended' and entry.status not in ('verified','under_review')) then
        raise exception 'Credential transition unavailable' using errcode='PT409';
    end if;
    if pg_column_size(p_input)>3000 or coalesce(p_input->>'reason','')='' then
        raise exception 'Review reason required' using errcode='22023';
    end if;
    if decision='verified' and (
        source_url is null or coalesce(p_input->>'reference','')=''
        or p_input->>'registry_state' is distinct from 'active'
        or p_input->>'registry_council' is distinct from entry.details->>'council'
        or app_private.credential_key(p_input->>'registry_number') is distinct from app_private.credential_key(entry.details->>'number')
        or app_private.credential_key(p_input->>'registry_name') is distinct from app_private.credential_key(entry.details->>'full_name')
        or (p_input->>'registry_qualifications' is not null and strpos(
            app_private.credential_key(entry.details->>'qualifications'),
            app_private.credential_key(p_input->>'registry_qualifications'))=0)
        or coalesce(p_input->>'identity_method','') not in ('in_person','institution_confirmation')
        or coalesce(p_input->>'identity_reference','')=''
    ) then
        raise exception 'Registry and identity evidence required' using errcode='22023';
    end if;
    update app_private.doctor_credentials set status=decision,revision=revision+1,
        updated_at=clock_timestamp(),reverify_at=case when decision='verified' then now()+interval '365 days' end
    where applicant=p_target returning * into entry;
    insert into app_private.doctor_credential_events(applicant,revision,actor,status,evidence)
    values(p_target,entry.revision,reviewer,decision,p_input || jsonb_build_object('source_url',source_url));
    return jsonb_build_object('application',to_jsonb(entry));
exception when unique_violation then
    raise exception 'A verified registration already uses these credentials' using errcode='PT409';
end;
$$;

create function app_api.doctor_credential_history(p_target uuid)
returns jsonb language plpgsql stable security definer set search_path=pg_catalog as $$
begin
    perform app_private.current_actor('admin');
    return jsonb_build_object('events',(
        select coalesce(jsonb_agg(to_jsonb(event) order by event.revision desc),'[]')
        from (select * from app_private.doctor_credential_events
              where applicant=p_target order by revision desc limit 25) event
    ));
end;
$$;

revoke all on function app_api.doctor_credential_self(jsonb), app_api.doctor_credential_queue(uuid),
    app_api.doctor_credential_review(uuid,jsonb), app_api.doctor_credential_history(uuid)
from public, anon, service_role, authenticator;
grant execute on function app_api.doctor_credential_self(jsonb), app_api.doctor_credential_queue(uuid),
    app_api.doctor_credential_review(uuid,jsonb), app_api.doctor_credential_history(uuid) to authenticated;

create function app_private.require_doctor_verification()
returns trigger language plpgsql security definer set search_path=pg_catalog as $$
begin
    if new.role='doctor' and not app_private.doctor_credential_current(new.id) then
        raise insufficient_privilege;
    end if;
    return new;
end;
$$;
revoke all on function app_private.require_doctor_verification() from public;
create trigger require_doctor_verification before insert or update of role on app_private.accounts
for each row execute function app_private.require_doctor_verification();
reset role;

set local role ezcare_identity;
create or replace function app_private.current_actor(
    p_role text default null,p_recent boolean default false,p_allow_missing boolean default false
)
returns uuid language plpgsql stable security definer set search_path=pg_catalog as $$
declare
    subject uuid := app_private.caller_id();
    claims jsonb := app_private.request_claims();
    account_role text;
    account_status text;
    cutoff timestamptz;
begin
    select account.role,account.status,account.sessions_valid_after into account_role,account_status,cutoff
    from app_private.accounts account where account.id=subject;
    if (account_role is null and not p_allow_missing)
        or (account_role is not null and account_status<>'active')
        or (p_role is not null and account_role is distinct from p_role)
        or (account_role='doctor' and not app_private.doctor_credential_current(subject))
        or not app_private.valid_session(subject,(claims->>'session_id')::uuid,cutoff,
            coalesce(account_role in ('doctor','admin'),false),claims->>'aal',
            app_private.token_totp_at(claims),p_recent) then
        raise exception 'Authorization required' using errcode='42501';
    end if;
    return subject;
end;
$$;
set local role ezcare_schema_owner;
revoke create on schema app_private from ezcare_identity, session_user;
reset role;
