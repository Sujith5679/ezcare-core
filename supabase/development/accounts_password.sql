-- Clean local Auth only. Keep the existing role, session, suspension and TOTP checks.
set local role ezcare_schema_owner;
grant create on schema app_private to session_user, ezcare_identity;
reset role;

create or replace view app_private.auth_amr_metadata with (security_barrier = true) as
select session_id, authentication_method, updated_at from auth.mfa_amr_claims
where authentication_method in ('otp', 'password', 'totp');

set local role ezcare_identity;
create or replace function app_private.valid_session(
    p_account uuid, p_session uuid, p_cutoff timestamptz, p_privileged boolean,
    p_aal text, p_totp_at bigint, p_recent boolean
)
returns boolean language sql stable security definer set search_path = pg_catalog
return exists (
    select 1
    from app_private.auth_session_metadata as session
    join app_private.auth_account_metadata as auth_user on auth_user.id = session.user_id
    where session.id = p_session and session.user_id = p_account
        and auth_user.email_confirmed_at is not null and auth_user.deleted_at is null
        and (auth_user.banned_until is null or auth_user.banned_until <= pg_catalog.clock_timestamp())
        and session.oauth_client_id is null
        and (session.not_after is null or session.not_after > pg_catalog.clock_timestamp())
        and (p_cutoff is null or session.created_at > p_cutoff)
        and exists (
            select 1 from app_private.auth_amr_metadata as amr
            where amr.session_id = session.id and amr.authentication_method in ('otp', 'password')
        )
        and (
            not p_privileged
            or (
                p_aal = 'aal2' and session.aal = 'aal2'
                and exists (
                    select 1
                    from app_private.auth_factor_metadata as factor
                    join app_private.auth_amr_metadata as amr on amr.session_id = session.id
                    where factor.id = session.factor_id and factor.user_id = session.user_id
                        and factor.factor_type = 'totp' and factor.status = 'verified'
                        and amr.authentication_method = 'totp'
                        and pg_catalog.floor(extract(epoch from amr.updated_at)) = p_totp_at
                        and amr.updated_at <= pg_catalog.clock_timestamp()
                        and (not p_recent
                            or amr.updated_at > pg_catalog.clock_timestamp() - interval '15 minutes')
                )
            )
        )
);
reset role;

-- GoTrue can auto-confirm an existing unconfirmed identity during duplicate signup.
-- In password mode allow automatic confirmation only for the new password signups
-- created by Core. Never add a first password to a previously passwordless row.
create function app_private.block_legacy_password_assignment()
returns trigger language plpgsql set search_path = pg_catalog as $$
begin
    if current_setting('ezcare.local_auth_mode', true) is distinct from 'otp'
        and (
            (coalesce(old.encrypted_password, '') = '' and coalesce(new.encrypted_password, '') <> '')
            or (
                old.email_confirmed_at is null and new.email_confirmed_at is not null
                and (
                    old.raw_user_meta_data ->> 'ezcare_password_signup' is distinct from 'v1'
                    or coalesce(old.encrypted_password, '') = ''
                )
            )
        )
    then
        raise exception 'Existing identity requires its original authentication method'
            using errcode = '42501';
    end if;
    return new;
end;
$$;
revoke all on function app_private.block_legacy_password_assignment() from public;
create trigger ezcare_protect_legacy_identity
before update of encrypted_password, email_confirmed_at on auth.users
for each row execute function app_private.block_legacy_password_assignment();

set local role ezcare_schema_owner;
revoke create on schema app_private from session_user, ezcare_identity;
reset role;
