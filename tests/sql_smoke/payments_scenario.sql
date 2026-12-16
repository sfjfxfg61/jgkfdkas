insert into users(user_id,first_name,ref) values (7,'Ann','pa'),(1,'Adm','direct');
insert into traffic_partners(telegram_user_id,code,display_name) values (99,'pa','Partner A');
insert into invoices(id,user_id,kind,profile_id,stars) values ('11111111-1111-1111-1111-111111111111',7,'boost',null,1000);
select reserve_checkout(7,'11111111-1111-1111-1111-111111111111'::uuid,1000,'XTR',24);          -- {"status":"ok"}
select process_stars_payment_v2(7,'ch1','pl',1000,'XTR','boost',0,30,'11111111-1111-1111-1111-111111111111'::uuid,null,true,null);   -- ok, 30 days, commission 300
select process_stars_payment_v2(7,'ch1','pl',1000,'XTR','boost',0,30,null,null,true,null);      -- duplicate
select process_stars_payment_v2(7,'ch2','pl2',250,'XTR','boost',0,1,null,null,true,null);       -- review / boost_active
select refund_payment_db(1,'test');                                                              -- boost revoked, commission voided
