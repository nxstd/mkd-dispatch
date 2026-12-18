-- Also applies to shifts created before standby dispatch was introduced.
BEGIN IMMEDIATE;
INSERT INTO crew(name) VALUES ('Р-01') ON CONFLICT(name) DO NOTHING;
INSERT OR IGNORE INTO standby SELECT id FROM crew WHERE name='Р-01';
INSERT OR IGNORE INTO skill
    SELECT id, system FROM crew CROSS JOIN (
        SELECT 'water' AS system UNION ALL SELECT 'power' UNION ALL SELECT 'heat'
    ) WHERE name='Р-01';
INSERT OR IGNORE INTO estimate
    SELECT c.id, b.id, CASE b.id WHEN 1 THEN 13 WHEN 2 THEN 11 ELSE 10 END
    FROM crew c CROSS JOIN building b
    WHERE c.name='Р-01' AND b.id IN (1,2,3);
COMMIT;
