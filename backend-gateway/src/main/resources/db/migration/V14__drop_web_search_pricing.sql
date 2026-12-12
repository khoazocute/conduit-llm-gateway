-- H5: tim web chuyen sang API tim kiem rieng (Tavily); phi moi luot lay tu cau hinh app.web-search.fee-usd,
-- khong con gan voi model nao trong bang gia. (Gia tri enum web_search_call cua V12 de lai, khong dung.)
DELETE FROM model_pricing WHERE unit_type = 'web_search_call';
