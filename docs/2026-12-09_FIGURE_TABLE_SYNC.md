# December 9 follow-up: Figure 2 and Table S1

Figure 2: author files retained byte-for-byte. One label changed from Primary to Focal. All three upstream input hashes, plotting CSV, caption, code and all seven output hashes match the author manifest.

Table S1: canonical Word, full-source script and survey-design CSV are updated from the author main project. The other three S1 CSVs are byte-identical. The author QC is included. Four historical NHANES raw demographic files from the supplied source archive match pinned hashes; the author raw_weight_counts function independently passed all four cycles (positive 9338, 9813, 9544, 14300; zero 418, 362, 427, 1260). Occupied design groups unchanged. The portable aggregate renderer calls the author formatter; regenerated paragraphs and every table cell match the author Word. Full private-source table rebuild, page-layout acceptance and scientific reanalysis were not performed.

Figure 1: existing editable source copied to main project by sync tool; current GitHub source already matches. Earlier WebP remains explicitly historical; final export not supplied.

No model, raw-data, frozen stage output or environment changes. No Stage 41 tests repeated. No publication or rights clearance.

Previous outer manifest SHA-256: 876a6a0d0a5546fc3d0418ed46de02762a0e7273c40650e17fca04a381459fb6
Previous inner manifest SHA-256: 9e245b38a7c4fe601a5a299c9fa52be614536736ebf25275924fc310bae5cae6

Changed/new file SHA-256 (before -> after):

- `README.md`: 3ac8438f22cef870224db54472e30e41cf2a16c174f85a1a6871e2dd504cda0c -> 091247fa6b0b748488a702a36a17ee9c2a9241aae4cc46d38b106f4ceaa039d5
- `docs/REPRODUCTION_STATUS.md`: b394e9cd30b49ea9184a6cda744da68e00a84747f542baa0072d5b3726caf00a -> a4b2f0b4ae327e8106df757a8b5c09729584edb525a29a09d3991b58112b52b2
- `research/09_Final_Figures_and_Tables/01_Main_Figures/Figure_02/Figure_02.pdf`: 5fba736aa15a2d9f36a33fd20ae105696fbee7b7c168cd06fa4cc3a351a90274 -> c8e1256f8c2a326bc9b1baebc3e4ec1be5e2fe4237ed8757337e0b05d0a60026
- `research/09_Final_Figures_and_Tables/01_Main_Figures/Figure_02/Figure_02.png`: new -> 6afb33b44c527246d3bf235074691aa2816693a3454063024e99d1a58cf87039
- `research/09_Final_Figures_and_Tables/01_Main_Figures/Figure_02/Figure_02.svg`: new -> 50571f7392af85a5fdc01fcd1d9bfd59e565a678759eddf0c6d019cfaede890d
- `research/09_Final_Figures_and_Tables/01_Main_Figures/Figure_02/Figure_02.tiff`: new -> 4f1d3867f9a839790389e7bc2f6f3cee98482ba34fbe3d3075f4f676ef9273a9
- `research/09_Final_Figures_and_Tables/04_Supplementary_Tables/Table_S01/Table_S01_QC_Report.json`: new -> 08406b0e64461c42ed0e487f19dd2859dc56bc010bdb79faef35804683953610
- `research/09_Final_Figures_and_Tables/04_Supplementary_Tables/Table_S01/Table_S01_Survey_Design.csv`: f75cb3cc4af8f068dd41d1e800ef1574c92cc46ab42d4fc63df40a2e07a0c19d -> 1fbddc4f2d96ef2447cb22145644b8a57069a5c35b9680d8bb4908d075dd5d91
- `research/09_Final_Figures_and_Tables/07_Figure_Quality_Reports/Figure_02_QC_Report.json`: new -> fea009f65725848d9165a60ef22da57f45b3fa351e8b69e473ea2affa5ecd572
- `research/09_Final_Figures_and_Tables/08_Figure_Table_Manifest/Figure_02_Manifest.json`: new -> fce731453dfc79778cea1b934dad5bb47d1445f88cb5664f1e1b74b65a640837
- `research/16_Figure_and_Table_Code/02_Main_Figure_Code/Figure_02_Incremental_Predictive_Performance.py`: 65a914c6527f2a6c7f7a3aab880265a8f65e5161457094c5c6078e36e3875537 -> 29d67ad0448378a3a9b5083671cfa1d612292de83a9cd1f65bf0909f74f2dc76
- `research/16_Figure_and_Table_Code/05_Supplementary_Table_Code/Table_S01_Study_Populations_and_Survey_Design.py`: 370d942ad62380bf2af117f33dc6c70d6653d844499193b85e3b2c24efbe9f91 -> 7d0137cac88d0b1b33e2d98592e21ff8c8ed51b9a7963db2da479da1fbfc6226
- `research/tools/render_tables.py`: 01b7bbe2b8ef1330938bf2664da63472b5ab3086dd429f911d3a6b332618cb8d -> 8025756410023ed7fd99e4020feef14faa5243af0f33f326a1c34273ae979b6e
- `submission/README.md`: a5f5e65033788ac03c18171bbe00bef7e62e7ab0032da5aaae7fb6431855fb36 -> b4f9fa86a393dfa0032e3fa0df203f586d18e151c7278a1fd5798cac9afd5550
- `submission/Supplementary_Tables/Table_S01.docx`: f63c792ddc1d0dd85659581dffdd02a29ded18f15cff845d738e861d78919ae5 -> 50c32557ad96adbe722be0b4d4b50d9c79e5ddbc8a90236452f5ed84ad99551c
