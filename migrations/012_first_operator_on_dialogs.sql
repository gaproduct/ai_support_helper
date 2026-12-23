-- Первый опознанный сотрудник, ответивший клиенту, на уровне диалога.
-- Повторное применение безопасно.
ALTER TABLE dialogs ADD COLUMN IF NOT EXISTS first_operator_id VARCHAR(320);
ALTER TABLE dialogs ADD COLUMN IF NOT EXISTS first_operator_at TIMESTAMPTZ;
ALTER TABLE dialogs ADD COLUMN IF NOT EXISTS first_operator_message_id VARCHAR(255);
ALTER TABLE dialogs ADD COLUMN IF NOT EXISTS first_operator_message_index INTEGER;
ALTER TABLE dialogs ADD COLUMN IF NOT EXISTS first_operator_status VARCHAR(32);
ALTER TABLE dialogs ADD COLUMN IF NOT EXISTS first_operator_computed_at TIMESTAMPTZ;
CREATE INDEX IF NOT EXISTS ix_dialogs_first_operator_id ON dialogs (first_operator_id);
