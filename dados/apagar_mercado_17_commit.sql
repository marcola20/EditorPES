-- VERSÃO QUE CONFIRMA SOZINHA (COMMIT no fim). Rodar com ON_ERROR_STOP: se qualquer comando falhar, nada é gravado.
BEGIN;

SELECT p."PlayerId", p."Name", p."Overall",
       (SELECT count(*) FROM "MarketItems" mi WHERE mi."PlayerId" = p."PlayerId")        AS itens,
       (SELECT count(*) FROM "MarketTransactions" mt WHERE mt."PlayerId" = p."PlayerId") AS transacoes,
       (SELECT count(*) FROM "TeamRosters" r WHERE r."PlayerId" = p."PlayerId")         AS em_time
FROM "Players" p
WHERE p."PlayerId" IN (1586, 1234, 811, 1580, 973, 1181, 1375, 1579, 994, 1046, 1350, 1411, 1344, 1485, 1585, 1635, 1525)
ORDER BY p."Name";

DELETE FROM "MarketTransactions" x WHERE x."PlayerId" IN (1586, 1234, 811, 1580, 973, 1181, 1375, 1579, 994, 1046, 1350, 1411, 1344, 1485, 1585, 1635, 1525) AND NOT EXISTS (SELECT 1 FROM "TeamRosters" r WHERE r."PlayerId" = x."PlayerId");
DELETE FROM "MarketItems"        x WHERE x."PlayerId" IN (1586, 1234, 811, 1580, 973, 1181, 1375, 1579, 994, 1046, 1350, 1411, 1344, 1485, 1585, 1635, 1525) AND NOT EXISTS (SELECT 1 FROM "TeamRosters" r WHERE r."PlayerId" = x."PlayerId");

SELECT (SELECT count(*) FROM "MarketItems" WHERE "PlayerId" IN (1586, 1234, 811, 1580, 973, 1181, 1375, 1579, 994, 1046, 1350, 1411, 1344, 1485, 1585, 1635, 1525)) AS itens_restantes,
       (SELECT count(*) FROM "MarketTransactions" WHERE "PlayerId" IN (1586, 1234, 811, 1580, 973, 1181, 1375, 1579, 994, 1046, 1350, 1411, 1344, 1485, 1585, 1635, 1525)) AS transacoes_restantes;

COMMIT;
