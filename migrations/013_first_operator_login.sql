-- Читаемый логин первого ответившего сотрудника.
ALTER TABLE dialogs ADD COLUMN IF NOT EXISTS first_operator_login VARCHAR(128);
CREATE INDEX IF NOT EXISTS ix_dialogs_first_operator_login ON dialogs (first_operator_login);
