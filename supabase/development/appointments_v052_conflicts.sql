-- Additive patient-time conflict protection; retain every existing record.
do $$ begin if current_database()<>'ezcare_clinical_synthetic' then raise exception 'Isolated database required'; end if; end $$;
set local role ezcare_appointment_owner;
-- All fictional slots last 30 minutes and start at fixed, non-overlapping times.
create unique index patient_slot_reservation on appointment_private.reservations(actor,profile,slot);
reset role;
