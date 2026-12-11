-- 00_verify_setup.sql : run as EXPENSE_APP to confirm the database is ready
SELECT USER                                   AS connected_user,
       SYS_CONTEXT('USERENV','CON_NAME')      AS pdb,
       TO_CHAR(SYSDATE,'DD-MON-YYYY HH24:MI') AS db_time
FROM   dual;
