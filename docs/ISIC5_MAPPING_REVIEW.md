# ISIC Rev. 5 links: draft for staff review

Draft links between GumaNext business types and imported ISIC Rev. 5 codes. Nothing here is imported until
staff review it and run `taxonomy-import-mappings` (see [TAXONOMY.md](TAXONOMY.md)).

91 business types, 157 links. Checked against the UN's explanatory notes
(ISIC5_Exp_Notes_2026-11-03.xlsx); a note starting "notes:" quotes what the notes say the code includes.
4 links are marked **closest match**: the notes don't name that activity, so the code is the
nearest one they describe. 0 links still need a check.

Relation says how the ISIC code compares with our type: **exact** (same scope), **broader** (the code covers
more than our type), **narrower** (the code covers only part of our type) or **related** (they overlap).

Not linked: the 16 broad groups (they would repeat their members' links) and `other_business`.

| Business type | ISIC | ISIC title | Relation | Note |
| --- | --- | --- | --- | --- |
| Accounting and Bookkeeping (`accounting`) | 6920 | Accounting, bookkeeping and auditing activities; tax consultancy | exact |  |
| Skin and Aesthetics (`aesthetic_clinic`) | 9622 | Beauty care and other beauty treatment activities | exact |  |
| Agricultural Supply (`agri_supply`) | 4773 | Retail sale of other new goods n.e.c. | broader | notes: retail of seeds, fertilizers and pet food |
| Agricultural Supply (`agri_supply`) | 4620 | Wholesale of agricultural raw materials and live animals | related | notes: wholesale of livestock feed |
| Agricultural Supply (`agri_supply`) | 4679 | Wholesale of chemicals, waste and scrap and other products n.e.c. | related | notes: wholesale of fertilisers and agrochemicals |
| Air-conditioning Service (`aircon_service`) | 4322 | Plumbing, heat and air-conditioning installation | narrower | installation |
| Air-conditioning Service (`aircon_service`) | 9522 | Repair and maintenance of household appliances and home and garden equipment | narrower | household repair |
| Appliance Repair (`appliance_repair`) | 9522 | Repair and maintenance of household appliances and home and garden equipment | narrower | household appliances |
| Appliance Repair (`appliance_repair`) | 9521 | Repair and maintenance of consumer electronics | narrower | TVs and other consumer electronics |
| Architecture and Engineering (`architecture_engineering`) | 7110 | Architectural and engineering, and related technical consultancy activities | exact |  |
| Music, Dance and Arts School (`arts_school`) | 8552 | Cultural education | narrower | music, dance and art lessons |
| Music, Dance and Arts School (`arts_school`) | 8551 | Sports and recreation education | narrower | sports lessons |
| Auto and Motorcycle Parts (`auto_parts`) | 4782 | Retail sale of motor vehicle parts and accessories | narrower | car parts |
| Auto and Motorcycle Parts (`auto_parts`) | 4783 | Retail sale of motorcycles, motorcycles parts and accessories | narrower | motorcycle parts |
| Auto Repair (`auto_repair`) | 9531 | Repair and maintenance of motor vehicles | exact | Rev. 5 places motor vehicle repair in division 95 |
| Bakery (`bakery`) | 1071 | Manufacture of bakery products | exact | bakeries that sell their own bread |
| Bar or Pub (`bar`) | 5630 | Beverage serving activities | exact |  |
| Barbershop (`barbershop`) | 9621 | Hairdressing and barber activities | broader | the class also covers hair salons |
| Rice Store (`bigasan`) | 4721 | Retail sale of food | broader |  |
| Cafe (`cafe`) | 5630 | Beverage serving activities | exact | notes: coffee houses and tea rooms |
| Cafe (`cafe`) | 5610 | Restaurants and mobile food service activities | related | cafes that mainly serve meals |
| Car Wash and Detailing (`car_wash`) | 9531 | Repair and maintenance of motor vehicles | broader | notes: washing and polishing; 8129 sends car washes here |
| Carinderia (`carinderia`) | 5610 | Restaurants and mobile food service activities | broader |  |
| Catering (`catering`) | 5621 | Event catering activities | narrower | events |
| Catering (`catering`) | 5629 | Other food service activities | narrower | regular catering for offices |
| Childcare (`childcare`) | 8890 | Other social work activities without accommodation | broader | notes: child day-care; 8510 sends day care here |
| Childcare (`childcare`) | 8510 | Pre-primary education | related | where the care includes preschool teaching |
| Cleaning and Pest Control (`cleaning_services`) | 8121 | General cleaning of buildings | narrower | general cleaning |
| Cleaning and Pest Control (`cleaning_services`) | 8129 | Other cleaning activities | narrower | notes: disinfecting and exterminating |
| Clothing and Fashion (`clothing`) | 4771 | Retail sale of clothing, footwear and leather articles | exact |  |
| Consulting (`consulting`) | 7020 | Business and other management consultancy activities | broader |  |
| Convenience Store (`convenience_store`) | 4711 | Non-specialized retail sale with food, beverages or tobacco predominating | broader |  |
| Courier and Logistics (`courier_logistics`) | 5320 | Courier activities | narrower | parcels |
| Courier and Logistics (`courier_logistics`) | 4923 | Freight transport by road | narrower | trucking goods |
| Crop Farm (`crop_farm`) | 0112 | Growing of rice | narrower | rice |
| Crop Farm (`crop_farm`) | 0113 | Growing of vegetables and melons, roots and tubers | narrower | vegetables, roots and tubers |
| Crop Farm (`crop_farm`) | 0122 | Growing of tropical and subtropical fruits | narrower | tropical fruit such as mango and banana |
| Dental Clinic (`dental_clinic`) | 8620 | Medical and dental practice activities | broader | the class also covers doctors |
| Diagnostic Laboratory (`diagnostic_lab`) | 8699 | Other human health activities n.e.c | broader | notes: X-ray, imaging and blood analysis laboratories |
| Electrical Services (`electrical`) | 4321 | Electrical installation | exact |  |
| Electronics and Gadgets (`electronics_retail`) | 4740 | Retail sale of information and communication equipment | narrower | phones and computers |
| Electronics and Gadgets (`electronics_retail`) | 4759 | Retail sale of electrical household appliances, furniture, lighting equipment and other household articles | narrower | appliances |
| Event Services (`event_services`) | 9690 | Other personal service activities n.e.c. | narrower | notes: wedding planners and organizers of private parties |
| Event Services (`event_services`) | 7729 | Rental and leasing of other personal and household goods | narrower | notes: rental of event equipment, tableware and furniture |
| Event Services (`event_services`) | 8230 | Organization of conventions and trade shows | related | notes: company events, conferences and trade shows |
| Event Services (`event_services`) | 9329 | Other amusement and recreation activities | related | notes: light and sound shows |
| Events Place (`event_venue`) | 6810 | Real estate activities with own or leased property | related | **closest match:** renting out owned non-residential buildings, e.g. exhibition halls |
| Fishery and Aquaculture (`fishery`) | 0311 | Marine fishing | narrower | sea fishing |
| Fishery and Aquaculture (`fishery`) | 0312 | Freshwater fishing | narrower | freshwater fishing |
| Fishery and Aquaculture (`fishery`) | 0321 | Marine aquaculture | narrower | sea farming |
| Fishery and Aquaculture (`fishery`) | 0322 | Freshwater aquaculture | narrower | fishpond farming |
| Gym and Fitness (`fitness`) | 9311 | Operation of sports facilities | broader | notes: fitness centers; 8551 sends their instruction here |
| Gym and Fitness (`fitness`) | 8551 | Sports and recreation education | related | independent coaches and yoga instruction |
| Florist (`florist`) | 4773 | Retail sale of other new goods n.e.c. | broader | notes: retail of flowers and plants |
| Food Processing (`food_manufacturing`) | 10 | Manufacture of food products | narrower | division: food products |
| Food Processing (`food_manufacturing`) | 11 | Manufacture of beverages | narrower | division: drinks |
| Food Stall or Kiosk (`food_stall`) | 5610 | Restaurants and mobile food service activities | broader | the class includes mobile food service and stands |
| Funeral Services (`funeral_services`) | 9630 | Funeral and related activities | exact |  |
| Furniture and Home (`furniture_home`) | 4759 | Retail sale of electrical household appliances, furniture, lighting equipment and other household articles | broader |  |
| Furniture Making (`furniture_making`) | 3101 | Manufacture of wooden furniture | narrower | wood, bamboo and rattan |
| Furniture Making (`furniture_making`) | 3102 | Manufacture of other furniture | narrower | metal and other |
| Garments and Textiles (`garments`) | 1410 | Manufacture of wearing apparel, except fur apparel | narrower | clothing |
| Garments and Textiles (`garments`) | 1392 | Manufacture of made-up textile articles, except apparel | narrower | made-up textiles such as linens |
| Construction Contractor (`general_contractor`) | 4100 | Construction of residential and non-residential buildings | narrower | building |
| Construction Contractor (`general_contractor`) | 4330 | Building completion and finishing | narrower | renovation and finishing |
| Grocery (`grocery`) | 4711 | Non-specialized retail sale with food, beverages or tobacco predominating | broader |  |
| Hair Salon (`hair_salon`) | 9621 | Hairdressing and barber activities | broader | the class also covers barbers |
| Handicrafts (`handicrafts`) | 1629 | Manufacture of other products of wood; manufacture of articles of cork, straw and plaiting materials | narrower | woven and plaited goods |
| Handicrafts (`handicrafts`) | 3290 | Other manufacturing n.e.c. | narrower | other crafts |
| Hardware and Building Supply (`hardware`) | 4752 | Retail sale of hardware, building materials, paints and glass | exact |  |
| Home-based Food Business (`home_food`) | 5610 | Restaurants and mobile food service activities | related | meals cooked to order |
| Home-based Food Business (`home_food`) | 1071 | Manufacture of bakery products | related | home bakers |
| Home-based Food Business (`home_food`) | 1075 | Manufacture of prepared meals and dishes | related | packed meals and dishes |
| Hotel or Inn (`hotel_inn`) | 5510 | Hotels and similar accommodation activities | exact |  |
| Insurance and Financial Services (`insurance_finance`) | 6622 | Activities of insurance agents and brokers | narrower | insurance agents |
| Insurance and Financial Services (`insurance_finance`) | 6495 | Other credit granting activities | narrower | notes: activities of pawnbrokers |
| Insurance and Financial Services (`insurance_finance`) | 6619 | Other activities auxiliary to financial service activities, except insurance and pension funding | narrower | **closest match:** remittance; notes list electronic funds transfer providers |
| Insurance and Financial Services (`insurance_finance`) | 6612 | Security and commodity contracts brokerage | narrower | notes: bureaux de change |
| Interior and Landscape Design (`interior_landscape`) | 7410 | Specialized design activities | narrower | interior design |
| Interior and Landscape Design (`interior_landscape`) | 8130 | Landscape service activities | narrower | planting and garden upkeep |
| Interior and Landscape Design (`interior_landscape`) | 7110 | Architectural and engineering, and related technical consultancy activities | narrower | notes: landscape design goes to 7110 |
| Interior and Landscape Design (`interior_landscape`) | 4330 | Building completion and finishing | related | fit-out work |
| Computer Shop (`internet_cafe`) | 6120 | Telecommunication reselling activities and intermediation service activities for telecommunication | broader | notes: internet access in facilities open to the public |
| Computer Shop (`internet_cafe`) | 9329 | Other amusement and recreation activities | related | notes: computer rooms for playing games |
| IT and Computer Services (`it_services`) | 9510 | Repair and maintenance of computers and communication equipment | narrower | computer repair |
| IT and Computer Services (`it_services`) | 6290 | Other information technology and computer service activities | narrower | notes: setting up personal computers and installing software |
| IT and Computer Services (`it_services`) | 6220 | Computer consultancy and computer facilities management activities | related | planning and designing computer systems and networks |
| IT and Computer Services (`it_services`) | 8019 | Security activities n.e.c. | related | notes: installing and monitoring alarm and security systems |
| IT and Computer Services (`it_services`) | 4321 | Electrical installation | related | network cabling |
| Laundry (`laundry`) | 9610 | Washing and cleaning of textile and fur products | exact |  |
| Law Office (`law_office`) | 6910 | Legal activities | broader |  |
| Livestock and Poultry (`livestock_poultry`) | 0141 | Raising of cattle and buffaloes | narrower | cattle and carabao |
| Livestock and Poultry (`livestock_poultry`) | 0144 | Raising of sheep and goats | narrower | goats |
| Livestock and Poultry (`livestock_poultry`) | 0145 | Raising of swine and pigs | narrower | pigs |
| Livestock and Poultry (`livestock_poultry`) | 0146 | Raising of poultry | narrower | poultry |
| LPG Dealer (`lpg_dealer`) | 4773 | Retail sale of other new goods n.e.c. | broader | notes: retail of bottled gas |
| Marketing and Design (`marketing_agency`) | 7310 | Advertising activities | narrower | advertising and social media |
| Marketing and Design (`marketing_agency`) | 7410 | Specialized design activities | narrower | graphic design |
| Medical Clinic (`medical_clinic`) | 8620 | Medical and dental practice activities | broader | the class also covers dentists |
| Welding and Carpentry (`metal_wood_works`) | 2511 | Manufacture of structural metal products | narrower | gates, grills and steel works |
| Welding and Carpentry (`metal_wood_works`) | 1622 | Manufacture of builders' carpentry and joinery | narrower | doors, windows and carpentry |
| Welding and Carpentry (`metal_wood_works`) | 3101 | Manufacture of wooden furniture | related | cabinets and built-in furniture |
| Motorcycle Repair (`motorcycle_repair`) | 9532 | Repair and maintenance of motorcycles | exact |  |
| Nail Salon (`nail_salon`) | 9622 | Beauty care and other beauty treatment activities | broader | the class covers all beauty treatments |
| Notary Public (`notary`) | 6910 | Legal activities | broader | notarial work is a legal activity |
| Optical Shop (`optical`) | 4773 | Retail sale of other new goods n.e.c. | broader | notes: activities of opticians |
| Optical Shop (`optical`) | 8699 | Other human health activities n.e.c | related | notes: optometry practitioners |
| Pet Grooming and Boarding (`pet_grooming`) | 9690 | Other personal service activities n.e.c. | broader | notes: boarding, grooming, sitting and training of pets |
| Pet Shop (`pet_supplies`) | 4773 | Retail sale of other new goods n.e.c. | broader | notes: retail of pet animals and pet food |
| Pharmacy (`pharmacy`) | 4772 | Retail sale of pharmaceutical and medical goods, cosmetic and toilet articles | broader | the class also covers cosmetics |
| Phone and Gadget Repair (`phone_repair`) | 9510 | Repair and maintenance of computers and communication equipment | broader | the class also covers computers |
| Photography and Video (`photo_video`) | 7420 | Photographic activities | narrower | photography |
| Photography and Video (`photo_video`) | 5911 | Motion picture, video and television programme production activities | narrower | video production |
| Physical Therapy (`physical_therapy`) | 8699 | Other human health activities n.e.c | broader |  |
| Plumbing (`plumbing`) | 4322 | Plumbing, heat and air-conditioning installation | broader | the class also covers heating and air-conditioning |
| Plumbing (`plumbing`) | 3700 | Sewerage | related | septic tank emptying |
| Printing (`printing`) | 1811 | Printing | broader |  |
| Printing (`printing`) | 1812 | Service activities related to printing | related | layout and finishing |
| Fresh Produce Seller (`produce_retail`) | 4721 | Retail sale of food | broader |  |
| Real Estate (`real_estate`) | 6810 | Real estate activities with own or leased property | narrower | renting out own property |
| Real Estate (`real_estate`) | 6821 | Intermediation service activities for real estate | narrower | brokers |
| Real Estate (`real_estate`) | 6829 | Other real estate activities on a fee or contract basis | narrower | property management |
| Church or Community Group (`religious_community`) | 9491 | Activities of religious organizations | narrower | churches |
| Church or Community Group (`religious_community`) | 9499 | Activities of other membership organizations n.e.c. | narrower | associations |
| Church or Community Group (`religious_community`) | 8890 | Other social work activities without accommodation | related | foundations doing social work |
| Resort (`resort`) | 5510 | Hotels and similar accommodation activities | broader | accommodation |
| Resort (`resort`) | 9329 | Other amusement and recreation activities | related | day-use pools and recreation |
| Restaurant (`restaurant`) | 5610 | Restaurants and mobile food service activities | broader | the class also covers mobile food service |
| Software Product (SaaS) (`saas`) | 5829 | Other software publishing | broader | **closest match:** own software sold to users is publishing; 6310 excludes publishing |
| Sari-sari Store (`sari_sari`) | 4711 | Non-specialized retail sale with food, beverages or tobacco predominating | broader |  |
| School (`school`) | 8510 | Pre-primary education | narrower | preschool |
| School (`school`) | 8520 | Primary education | narrower | elementary |
| School (`school`) | 8531 | General secondary education | narrower | high school |
| School (`school`) | 8540 | Tertiary education | narrower | college |
| School and Office Supplies (`school_office_supplies`) | 4761 | Retail sale of books, newspapers, stationery and office supplies | exact |  |
| Spa and Massage (`spa_massage`) | 9623 | Day spa, sauna and steam bath activities | broader | notes: day spas and non-medical massage salons |
| Spa and Massage (`spa_massage`) | 8699 | Other human health activities n.e.c | related | notes: medical massage, shiatsu and Thai massage go to 8699 |
| Tailoring and Dressmaking (`tailoring`) | 1410 | Manufacture of wearing apparel, except fur apparel | narrower | notes: custom tailoring |
| Tailoring and Dressmaking (`tailoring`) | 9529 | Repair and maintenance of other personal and household goods | narrower | notes: repair and alteration of clothing |
| Skills Training (`training_center`) | 8559 | Other education n.e.c. | narrower | work skills and language courses |
| Skills Training (`training_center`) | 8553 | Driving school activities | narrower | driving schools |
| Travel and Tours (`travel_agency`) | 7911 | Travel agency activities | narrower | booking travel |
| Travel and Tours (`travel_agency`) | 7912 | Tour operator activities | narrower | running tours |
| Tutoring and Review Center (`tutorial`) | 8559 | Other education n.e.c. | broader | notes: academic tutoring and examination review courses |
| Secondhand Clothing (`ukay_ukay`) | 4774 | Retail sale of second-hand goods | broader |  |
| Vehicle Rental and Transport (`vehicle_rental`) | 7710 | Rental and leasing of motor vehicles | narrower | renting out cars and vans |
| Vehicle Rental and Transport (`vehicle_rental`) | 4922 | Other passenger land transport | narrower | hired passenger transport such as vans for hire |
| Veterinary Clinic (`veterinary`) | 7500 | Veterinary activities | exact |  |
| Tire and Vulcanizing (`vulcanizing`) | 9531 | Repair and maintenance of motor vehicles | broader | notes: repair, fitting or replacement of tubes and tyres |
| Tire and Vulcanizing (`vulcanizing`) | 4782 | Retail sale of motor vehicle parts and accessories | related | selling tires |
| Water Refilling Station (`water_refilling`) | 1105 | Manufacture of soft drinks; production of mineral waters and other bottled waters | related | **closest match:** notes: other bottled waters; 'merely bottling' is excluded |
| Water Refilling Station (`water_refilling`) | 3600 | Water collection, treatment and supply | related | notes: treatment of water and delivery by truck |
| Water Refilling Station (`water_refilling`) | 4722 | Retail sale of beverages | related | selling drinking water |
| Web and Software Development (`web_development`) | 6219 | Other computer programming activities | broader |  |
| Food Wholesale (`wholesale_food`) | 4630 | Wholesale of food, beverages and tobacco | broader |  |
| Food Wholesale (`wholesale_food`) | 4620 | Wholesale of agricultural raw materials and live animals | related | unprocessed farm produce |
| General Wholesale (`wholesale_general`) | 4690 | Non-specialized wholesale trade | broader |  |
