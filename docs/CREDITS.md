# Image credits

Every photograph in AI DJ Studio comes from Wikimedia Commons and is released under CC0 or is in the public domain. Neither needs a credit, but each one is credited here anyway, with a link to its source page, so anyone can check the licence.

The track and artist names are fictional, and so are the music facts. A cover photo only sets a mood for a track; it does not depict it.

## How the images were chosen

- Sourced through the Wikimedia Commons API, keeping only files whose licence field reads CC0 or Public domain.
- Looked at by eye before use. Photographs showing a recognisable face, a readable number plate, a logo, a weapon or visible text were rejected.
- Each cover is cropped square, resized to 400 px and saved as WebP, with a 32 px version for the glow behind the now-playing panel. The glow copy is dimmed so its brightest pixel stays under a measured limit.
- Each hero photo is tone-mapped and always sits under a fixed dark shade. The contrast of all six text colours against the brightest possible pixel is measured and tested (`frontend/src/components/PhotoBanner.test.tsx`, `frontend/src/components/tracks/coverAssets.test.ts`).
- Covers uploaded by an admin through the Admin page (D-75) are not listed here. They are stored under the server's media folder, not in the repository, and the admin who uploads one is responsible for having the right to use it.
- The original files are not kept in the repository. The sourcing is described in [DECISIONS.md](DECISIONS.md) (D-74).

## Page photographs

| Used for | Photograph | Creator | Licence |
|---|---|---|---|
| Sign-in page, About panel | [PIXNIO-1094468-aurora borealis.jpg](https://commons.wikimedia.org/wiki/File:PIXNIO-1094468-aurora_borealis.jpg) | Yuliya | CC0 |
| Home page banner | [Price Building illuminated at night in Quebec City.jpg](https://commons.wikimedia.org/wiki/File:Price_Building_illuminated_at_night_in_Quebec_City.jpg) | Wilfredo Rodríguez (Wilfredor) | CC0 |
| Waiting room | [Center of the Milky Way Galaxy IV – Composite.jpg](https://commons.wikimedia.org/wiki/File:Center_of_the_Milky_Way_Galaxy_IV_%E2%80%93_Composite.jpg) | NASA/JPL-Caltech/ESA/CXC/STScI | Public domain |
| Library banner | [Vinyl collection at a record store (Unsplash).jpg](https://commons.wikimedia.org/wiki/File:Vinyl_collection_at_a_record_store_(Unsplash).jpg) | Mr Cup / Fabien Barral iammrcup | CC0 |
| Empty Liked page | [Lake Ontario Sunrise (44502790244).jpg](https://commons.wikimedia.org/wiki/File:Lake_Ontario_Sunrise_(44502790244).jpg) | Joe deSousa | CC0 |

## Track covers

| Track | Photograph | Creator | Licence |
|---|---|---|---|
| Night Drive (t_2001) | [The lights of nights.jpg](https://commons.wikimedia.org/wiki/File:The_lights_of_nights.jpg) | Mythili Perumal | CC0 |
| Paper Lanterns (t_2002) | [Japanese Paper Lantern.png](https://commons.wikimedia.org/wiki/File:Japanese_Paper_Lantern.png) | Raphoxrr | CC0 |
| Afterglow Run (t_2003) | [Sunset gone, bright, sep 11 2026.jpg](https://commons.wikimedia.org/wiki/File:Sunset_gone,_bright,_sep_11_2026.jpg) | Logan M Diel | CC0 |
| Redline (t_2004) | [Eiffel Tower at night, Paris 24 June 2021 01.jpg](https://commons.wikimedia.org/wiki/File:Eiffel_Tower_at_night,_Paris_24_June_2021_01.jpg) | Pierre Blaché from Paris, France | CC0 |
| Static Bloom (t_2005) | [Macro Flower Shot.jpg](https://commons.wikimedia.org/wiki/File:Macro_Flower_Shot.jpg) | Fancibaer | CC0 |
| Copper Skyline (t_2006) | [Victoria Harbour skyscrapers.jpg](https://commons.wikimedia.org/wiki/File:Victoria_Harbour_skyscrapers.jpg) | Wilfredo Rodríguez (Wilfredor) | CC0 |
| Midnight Relay (t_2007) | [Evening Bridge (51504543489).jpg](https://commons.wikimedia.org/wiki/File:Evening_Bridge_(51504543489).jpg) | Savannah River Site | Public domain |
| Slow Orbit (t_2008) | [Space Shuttle Discovery under a full moon, 03-11-09.jpg](https://commons.wikimedia.org/wiki/File:Space_Shuttle_Discovery_under_a_full_moon,_03-11-09.jpg) | NASA/Bill Inglais | Public domain |
| Cedar Rain (t_2009) | [Magic Forest after Rain 2.jpg](https://commons.wikimedia.org/wiki/File:Magic_Forest_after_Rain_2.jpg) | PixiePossum | CC0 |
| Porch Light (t_2010) | [Porch, 822 Washington Street, Cape May, 2007.jpg](https://commons.wikimedia.org/wiki/File:Porch,_822_Washington_Street,_Cape_May,_2007.jpg) | DimiTalen | CC0 |
| Honey Hours (t_2011) | [Backlit Margarita Island Sunset in Las Guevaras, Venezuela CaptureNX2.jpg](https://commons.wikimedia.org/wiki/File:Backlit_Margarita_Island_Sunset_in_Las_Guevaras,_Venezuela_CaptureNX2.jpg) | Wilfredo Rodríguez (Wilfredor) | CC0 |
| Breakpoint (t_2012) | [Thunderstorm (lightning).jpg](https://commons.wikimedia.org/wiki/File:Thunderstorm_(lightning).jpg) | Thisik | CC0 |
| Breakpoint (Half-Time Mix) (t_2013) | [Mountains-forest-fog-mist (24244093431).jpg](https://commons.wikimedia.org/wiki/File:Mountains-forest-fog-mist_(24244093431).jpg) | www.Pixel.la Free Stock Photos | CC0 |
| Low Tide (t_2014) | [Tidal Flats from above. (17207941857).jpg](https://commons.wikimedia.org/wiki/File:Tidal_Flats_from_above._(17207941857).jpg) | Bernard Spragg. NZ from Christchurch, New Zealand | CC0 |
| Tidal Rush (t_2015) | [Waves in sea.jpg](https://commons.wikimedia.org/wiki/File:Waves_in_sea.jpg) | Saral Shots | CC0 |
| Copper Avenue (t_2016) | [Chateau Frontenac illuminated at night in Quebec City.jpg](https://commons.wikimedia.org/wiki/File:Chateau_Frontenac_illuminated_at_night_in_Quebec_City.jpg) | Wilfredo Rodríguez (Wilfredor) | CC0 |
| Bright Atlas (t_2017) | [Ferranti Atlas computer control console from the University of London, about 1964 - Science Museum, London - DSC05584.jpg](https://commons.wikimedia.org/wiki/File:Ferranti_Atlas_computer_control_console_from_the_University_of_London,_about_1964_-_Science_Museum,_London_-_DSC05584.jpg) | Daderot | CC0 |
| Lunar Avenue (t_2018) | [Rogland moonlit night – Panorama (Greg Zaal via Poly Haven).jpg](https://commons.wikimedia.org/wiki/File:Rogland_moonlit_night_%E2%80%93_Panorama_(Greg_Zaal_via_Poly_Haven).jpg) | Greg Zaal | CC0 |
| Glass Relay (t_2019) | [Glass facade edge (Unsplash).jpg](https://commons.wikimedia.org/wiki/File:Glass_facade_edge_(Unsplash).jpg) | Dmitrii Medvedev dmitriime2dev | CC0 |
| Midnight Parade (t_2020) | [Fireworks in Sevierville, Tennessee on 4th of July - 1.jpg](https://commons.wikimedia.org/wiki/File:Fireworks_in_Sevierville,_Tennessee_on_4th_of_July_-_1.jpg) | Roc0ast3r | CC0 |
| Velvet Garden (t_2021) | [Purple flowers against palm leaves in public flower bed in Charco Azul.jpg](https://commons.wikimedia.org/wiki/File:Purple_flowers_against_palm_leaves_in_public_flower_bed_in_Charco_Azul.jpg) | Gerda Arendt | CC0 |
| Salt Frequency (t_2022) | [Sunrise at the Bonneville Salt Flats 2.jpg](https://commons.wikimedia.org/wiki/File:Sunrise_at_the_Bonneville_Salt_Flats_2.jpg) | Mx. Granger | CC0 |
| Amber Relay (t_2023) | [Sunset over the hills of Amber Cove, 30 December 2018.jpg](https://commons.wikimedia.org/wiki/File:Sunset_over_the_hills_of_Amber_Cove,_30_December_2018.jpg) | Joe deSousa | CC0 |
| Silver Echo (t_2024) | [Misty Lake Pukaki and Mt Cook. (17717782294).jpg](https://commons.wikimedia.org/wiki/File:Misty_Lake_Pukaki_and_Mt_Cook._(17717782294).jpg) | Bernard Spragg. NZ from Christchurch, New Zealand | CC0 |
| Quiet Drift (t_2025) | [Snowy field - Panorama (Andreas Mischok via Poly Haven).jpg](https://commons.wikimedia.org/wiki/File:Snowy_field_-_Panorama_(Andreas_Mischok_via_Poly_Haven).jpg) | Andreas Mischok (https://polyhaven.com/all?a=Andreas%20Mischok / https://web.archive.org/web/20230911202739/https://poly | CC0 |
| Wild Window (t_2026) | [Window with Potted Plants and Decorative Grate.jpg](https://commons.wikimedia.org/wiki/File:Window_with_Potted_Plants_and_Decorative_Grate.jpg) | Vocis7473 | CC0 |
| Neon Current (t_2027) | [Welcome and Chicken Neon Sign Illuminates Kennedy Square in Markham, Ontario.jpg](https://commons.wikimedia.org/wiki/File:Welcome_and_Chicken_Neon_Sign_Illuminates_Kennedy_Square_in_Markham,_Ontario.jpg) | Williamf1006 | CC0 |
| Midnight Skyline (t_2028) | [City Lights of the United States 2012.jpg](https://commons.wikimedia.org/wiki/File:City_Lights_of_the_United_States_2012.jpg) | NASA Earth Observatory | Public domain |
| Open Season (t_2029) | [Purple wild flowers in Manali India.jpg](https://commons.wikimedia.org/wiki/File:Purple_wild_flowers_in_Manali_India.jpg) | Rahul Mahasamund | CC0 |
| Marble Window (t_2030) | [The Blue Marble, AS17-148-22727.jpg](https://commons.wikimedia.org/wiki/File:The_Blue_Marble,_AS17-148-22727.jpg) | Harrison Schmitt / Apollo 17 | Public domain |
| Quiet Weather (t_2031) | [Calm Blue Lake.jpg](https://commons.wikimedia.org/wiki/File:Calm_Blue_Lake.jpg) | Milnegri | CC0 |
| Lunar Signal (t_2032) | [Transmission tower of a high-voltage overhead powerlines File 004.jpg](https://commons.wikimedia.org/wiki/File:Transmission_tower_of_a_high-voltage_overhead_powerlines_File_004.jpg) | Novoklimov | CC0 |
| Velvet Bloom (t_2033) | [Edge Petals (33758782291).jpg](https://commons.wikimedia.org/wiki/File:Edge_Petals_(33758782291).jpg) | Alan Levine from Strawberry, United States | CC0 |
| Marble Current (t_2034) | [River landscape with rocks and trees.jpg](https://commons.wikimedia.org/wiki/File:River_landscape_with_rocks_and_trees.jpg) | Mshuang2 | CC0 |
| Velvet Circuit (t_2035) | [Etched circuit board after cleaning.jpg](https://commons.wikimedia.org/wiki/File:Etched_circuit_board_after_cleaning.jpg) | Tinux | CC0 |
| Hollow Skyline (t_2036) | [Foggy City Silhouettes (Unsplash).jpg](https://commons.wikimedia.org/wiki/File:Foggy_City_Silhouettes_(Unsplash).jpg) | Piotr Gaertig pgaert | CC0 |
| Violet Lanterns (t_2037) | [Twilight December 30, 2016.jpg](https://commons.wikimedia.org/wiki/File:Twilight_December_30,_2016.jpg) | diego_torres | CC0 |
| Wild Atlas (t_2038) | [Taunus mountain range during fog.png](https://commons.wikimedia.org/wiki/File:Taunus_mountain_range_during_fog.png) | Greg200906 | CC0 |
| Bright Harbour (t_2039) | [Transocean Prospect - IMO 8753706 - by night Port of Rotterdam 24January2006.jpg](https://commons.wikimedia.org/wiki/File:Transocean_Prospect_-_IMO_8753706_-_by_night_Port_of_Rotterdam_24January2006.jpg) | Alf van Beem | CC0 |
| Marble Circuit (t_2040) | [Lines (240742239).jpeg](https://commons.wikimedia.org/wiki/File:Lines_(240742239).jpeg) | Reinhard Wolf | CC0 |
| Glass Harbour (t_2041) | [Clonmacnoise Marina.png](https://commons.wikimedia.org/wiki/File:Clonmacnoise_Marina.png) | A.-K. D. | CC0 |
| Copper Lanterns (t_2042) | [Copper, Central Mine, Keweenaw County, Michigan - Dr. Ed David Collection - University of Arizona Mineral Museum - University of Arizona - Tucson, AZ - cleanbackground.jpg](https://commons.wikimedia.org/wiki/File:Copper,_Central_Mine,_Keweenaw_County,_Michigan_-_Dr._Ed_David_Collection_-_University_of_Arizona_Mineral_Museum_-_University_of_Arizona_-_Tucson,_AZ_-_cleanbackground.jpg) | Eric Polk | CC0 |
| Electric Engine (t_2043) | [Land Rover fire engine at Worthing open day 2024 07.jpg](https://commons.wikimedia.org/wiki/File:Land_Rover_fire_engine_at_Worthing_open_day_2024_07.jpg) | HJ Mitchell | CC0 |
| Bright Window (t_2044) | [Brick building with shutters (Unsplash).jpg](https://commons.wikimedia.org/wiki/File:Brick_building_with_shutters_(Unsplash).jpg) | mvp mvp | CC0 |
| Glass Circuit (t_2045) | [Mirrored Disco Ball with Light and Motor.jpg](https://commons.wikimedia.org/wiki/File:Mirrored_Disco_Ball_with_Light_and_Motor.jpg) | Catboy69 | CC0 |
| Fading Window (t_2046) | [Christ Church, Church Drive, Port Sunlight (NHLE Code 1075492) (April 2024) (Stained Glass Window) (1).jpg](https://commons.wikimedia.org/wiki/File:Christ_Church,_Church_Drive,_Port_Sunlight_(NHLE_Code_1075492)_(April_2024)_(Stained_Glass_Window)_(1).jpg) | User:Hassocks5489 | CC0 |
| Quiet Static (t_2047) | [Retro TV on suburban road (Unsplash).jpg](https://commons.wikimedia.org/wiki/File:Retro_TV_on_suburban_road_(Unsplash).jpg) | Frank Okay frankokay | CC0 |
| Slow Season (t_2048) | [Autumn leaves Все краски осени Листья клена 21.jpg](https://commons.wikimedia.org/wiki/File:Autumn_leaves_%D0%92%D1%81%D0%B5_%D0%BA%D1%80%D0%B0%D1%81%D0%BA%D0%B8_%D0%BE%D1%81%D0%B5%D0%BD%D0%B8_%D0%9B%D0%B8%D1%81%D1%82%D1%8C%D1%8F_%D0%BA%D0%BB%D0%B5%D0%BD%D0%B0_21.jpg) | Tsyganov Sergey | CC0 |
| Glass Echo (t_2049) | [Prism flat rainbow (cropped).jpg](https://commons.wikimedia.org/wiki/File:Prism_flat_rainbow_(cropped).jpg) | User:Kelvinsong | CC0 |
| Northern Current (t_2050) | [Lofoten, Norway (Unsplash).jpg](https://commons.wikimedia.org/wiki/File:Lofoten,_Norway_(Unsplash).jpg) | Johannes Groll followhansi | CC0 |
| Hollow Static (t_2051) | [Budova CR Vinohr 12 Vitrina s Radii B.jpg](https://commons.wikimedia.org/wiki/File:Budova_CR_Vinohr_12_Vitrina_s_Radii_B.jpg) | Mojmir Churavy | CC0 |
| Crimson Relay (t_2052) | [Cerise sunset over Tuntorp.jpg](https://commons.wikimedia.org/wiki/File:Cerise_sunset_over_Tuntorp.jpg) | W.carter | CC0 |
| Hollow Parade (t_2053) | [Graffiti at Kolkos, Tampere Jun2011 001.jpg](https://commons.wikimedia.org/wiki/File:Graffiti_at_Kolkos,_Tampere_Jun2011_001.jpg) | Methem (Mikko J. Putkonen) | CC0 |
| Velvet Lanterns (t_2054) | [Chinese-lanterns-1394958.jpg](https://commons.wikimedia.org/wiki/File:Chinese-lanterns-1394958.jpg) | wiroj from Pixabay | CC0 |
| Wild Avenue (t_2055) | [Littlehampton Bonfire 2026-10-25 (8).jpg](https://commons.wikimedia.org/wiki/File:Littlehampton_Bonfire_2026-10-25_(8).jpg) | Andy Li | CC0 |
| Northern Atlas (t_2056) | [Vulpes lagopus in Iceland.jpg](https://commons.wikimedia.org/wiki/File:Vulpes_lagopus_in_Iceland.jpg) | Jonatan Pie (unsplash.com/@r3dmax) | CC0 |
| Distant Relay (t_2057) | [Long Mountain Ridge (Unsplash).jpg](https://commons.wikimedia.org/wiki/File:Long_Mountain_Ridge_(Unsplash).jpg) | Mathieu Daix mathieudaix | CC0 |
| Violet Satellite (t_2058) | [Giant Microwave Radio Telescope.jpg](https://commons.wikimedia.org/wiki/File:Giant_Microwave_Radio_Telescope.jpg) | Igoressen | CC0 |
| Salt Skyline (t_2059) | [Maranjab Desert, Isfahan province-IRAN- Sumsung Mobile Photography- Mustafa meraji 37.jpg](https://commons.wikimedia.org/wiki/File:Maranjab_Desert,_Isfahan_province-IRAN-_Sumsung_Mobile_Photography-_Mustafa_meraji_37.jpg) | Mostafameraji | CC0 |
| Hollow Relay (t_2060) | [Dark Empty Tunnel.jpg](https://commons.wikimedia.org/wiki/File:Dark_Empty_Tunnel.jpg) | TomIsNotResponding | CC0 |

The machine-readable lists are `frontend/public/covers/credits.json` and `frontend/public/scenes/credits.json`.

