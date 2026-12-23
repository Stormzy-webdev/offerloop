-- Older databases were seeded with a more specific wording of this question. Make it generic.
UPDATE answers SET question = 'Why are you moving into software?'
WHERE question LIKE 'Why are you moving from % into software?';
