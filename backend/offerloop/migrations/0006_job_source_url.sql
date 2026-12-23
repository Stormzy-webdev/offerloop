-- The link to the advert, so the original page is one click away.
ALTER TABLE jobs ADD COLUMN source_url TEXT NOT NULL DEFAULT '';
