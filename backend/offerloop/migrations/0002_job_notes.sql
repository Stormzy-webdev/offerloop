-- Private notes on a job: anything worth remembering (who you spoke to,
-- what they said in the interview). Never sent anywhere or shown to Claude.
ALTER TABLE jobs ADD COLUMN notes TEXT NOT NULL DEFAULT '';
