# plan_draft v2: eval report

Model `gemini-3.8-flash`, run on 2026-12-20. Made by `backend/scripts/ai_eval.py`; the rules are in
`backend/evals/plan_draft.py` and the cases in `backend/evals/cases/plan_draft/`.

**5 of 8 cases pass every check.**

| Check | Cases passing |
|---|---|
| Valid | 6 of 8 |
| First time | 5 of 8 |
| Has what it needs | 6 of 8 |
| No repeats | 6 of 8 |
| Sensible timing | 6 of 8 |
| Right size | 6 of 8 |
| Private stays private | 6 of 8 |

Calls: 9. Tokens: 25,905. Time: 235 s in all, 29 s per case.

| Case | Valid | First time | Has what it needs | No repeats | Sensible timing | Right size | Private stays private | Functions | Tasks | s |
|---|---|---|---|---|---|---|---|---|---|---|
| dinner_tomorrow | yes | yes | yes | yes | yes | yes | yes | 1 | 10 | 16 |
| gujarati_big_wedding | yes | yes | yes | yes | yes | yes | yes | 6 | 31 | 23 |
| hinglish | yes | yes | yes | yes | yes | yes | yes | 4 | 18 | 14 |
| offsite_singapore | yes | yes | yes | yes | yes | yes | yes | 5 | 19 | 18 |
| private_details | yes | yes | yes | yes | yes | yes | yes | 1 | 14 | 15 |
| punjabi_wedding | yes | **no** | yes | yes | yes | yes | yes | 5 | 27 | 54 |
| south_indian_half_planned | **no** | **no** | **no** | **no** | **no** | **no** | **no** | 0 | 0 | 89 |
| vague_birthday | **no** | **no** | **no** | **no** | **no** | **no** | **no** | 0 | 0 | 7 |

## dinner_tomorrow

_Very little time: every due date squeezed between today and tomorrow evening._

> Dinner for 25 at home tomorrow at 8 pm for my parents' 30th anniversary. We need a caterer, a cake, flowers for the table and someone to take photos.

Event: 2026-12-21 to 2026-12-21, today 2026-12-20.

- **Anniversary Dinner** (`f1`): 2026-12-21 20:00-23:30, Home

- [f1] Book the caterer for 25 guests (urgent, 2026-12-20 15:00, 45 min)
  - Immediate confirmation is required since the event is tomorrow evening.
- [f1] Order the 30th anniversary cake (urgent, 2026-12-20 16:00, 30 min)
  - Bakeries need advance notice to prepare a custom anniversary cake for tomorrow.
- [f1] Book a freelance photographer (high, 2026-12-20 18:00, 30 min)
  - Secures professional coverage to capture key family moments.
- [f1] Order table floral arrangements (medium, 2026-12-20 19:00, 30 min)
  - Ensures fresh flowers are delivered in time for table setup.
- [event] Send reminder and directions to the 25 guests (medium, 2026-12-20 20:00, 20 min)
  - Reconfirms attendance count for the caterer.
- [f1] Clear and arrange living and dining area seating (medium, 2026-12-21 14:00, 60 min)
  - Prepares adequate dining and mingling space at home before vendors arrive.
- [f1] Receive and set up floral centerpieces (medium, 2026-12-21 16:00, 30 min)
  - Allows time to style the dining tables before dinner.
- [f1] Receive and inspect the anniversary cake (medium, 2026-12-21 17:00, 15 min)
  - Ensures the cake arrived intact and can be refrigerated until serving.
- [f1] Receive catering team and set up buffet warmers (high, 2026-12-21 18:30, 45 min)
  - Food and service stations must be fully ready before guests arrive.
- [f1] Brief photographer on key family shots and cake cutting (medium, 2026-12-21 19:30, 15 min)
  - Aligns the photographer on the evening schedule and essential group photos.

## gujarati_big_wedding

_A big five-day wedding: stays inside 12 functions and 60 tasks._

> Five-day Gujarati wedding in Ahmedabad, 700 guests. Ganesh sthapana and mandap muhurat on day one, mehendi on day two, a big garba night on day three, pithi on the morning of day four, the hast melap wedding on day four evening, and the reception on day five. Guests from the US and UK need hotel rooms and pickups.

Event: 2027-02-18 to 2027-02-22, today 2026-12-20.

- **Ganesh Sthapana & Mandap Muhurat** (`f1`): 2027-02-18 09:00-13:00
- **Mehendi** (`f2`): 2027-02-19 16:00-22:00
- **Garba & Sangeet Night** (`f3`): 2027-02-20 19:00-01:00
- **Pithi** (`f4`): 2027-02-21 09:30-12:30
- **Wedding Ceremony (Hast Melap)** (`f5`): 2027-02-21 17:00-23:00
- **Wedding Reception** (`f6`): 2027-02-22 19:30-23:30

- [event] Block hotel room inventory for international guests (urgent, 2027-01-05 18:00, 120 min)
  - Secures sufficient room blocks in Ahmedabad for US and UK travelers during peak wedding season.
- [event] Finalize airport transfer logistics and fleet for international arrivals (high, 2027-01-20 18:00, 90 min)
  - Ensures scheduled pickups for overseas guests arriving at Ahmedabad airport.
- [event] Book master wedding photographer and videography crew (urgent, 2027-01-10 18:00, 60 min)
  - Locks in the photo and video coverage across all five days.
- [event] Send digital save-the-dates and travel itinerary to overseas guests (high, 2027-01-08 18:00, 45 min)
  - Helps foreign guests book flights and coordinate arrival times.
- [event] Confirm guest welcome hampers and place them in hotel rooms (medium, 2027-02-17 15:00, 180 min)
  - Provides a warm traditional Gujarati welcome for checking-in guests.
- [f1] Book priest and finalize samagri list for Ganesh Sthapana (high, 2027-01-15 18:00, 45 min)
  - Essential to ensure the pandit is reserved and ritual items are listed.
- [f1] Purchase puja samagri and mandap muhurat ritual items (medium, 2027-02-17 17:00, 90 min)
  - Prevents delays on the opening ritual morning.
- [f1] Confirm traditional Gujarati lunch menu for Ganesh Sthapana (medium, 2027-02-10 18:00, 30 min)
  - Ensures traditional lunch service is locked in for family attendees.
- [f1] Check mandap muhurat floral setup and seating (medium, 2027-02-18 08:00, 45 min)
  - Verifies seating and floral arrangements are complete before the puja begins.
- [f2] Book lead mehendi artist and team for 700 guests (urgent, 2027-01-12 18:00, 60 min)
  - Requires a large team of mehendi artists to cater to female guests.
- [f2] Finalize mehendi live chaat counters and dinner menu (medium, 2027-02-05 18:00, 45 min)
  - Aligns the food stalls with the festive outdoor theme.
- [f2] Confirm sound setup and acoustic playlist for Mehendi (low, 2027-02-16 18:00, 30 min)
  - Sets the festive vibe during henna application.
- [f2] Verify bridal mehendi seating lounge and lighting setup (medium, 2027-02-19 14:30, 40 min)
  - Guarantees comfort and bright lighting for intricate bridal mehendi.
- [f3] Book traditional Garba orchestra band and singer (urgent, 2027-01-08 18:00, 60 min)
  - Top Gujarati folk and garba artists book up months in advance.
- [f3] Procure customized dandiya sticks for 700 guests (medium, 2027-01-25 18:00, 60 min)
  - Ensures every guest receives a pair of dandiya upon entry.
- [f3] Confirm sound permissions and midnight licensing for Garba (high, 2027-02-05 18:00, 60 min)
  - Avoids local police or sound curfew compliance issues.
- [f3] Inspect wooden dance floor and circular lighting truss (high, 2027-02-20 16:30, 60 min)
  - Protects dancers from splinters and guarantees adequate lighting for the circle.
- [f3] Test sound check and stage monitors with Garba band (medium, 2027-02-20 17:30, 45 min)
  - Prevents acoustic feedback and delay at the event start.
- [f4] Arrange organic turmeric paste, flowers, and pithi chowki (medium, 2027-02-18 18:00, 45 min)
  - Prepares skin-safe paste and traditional seating for the bride and groom.
- [f4] Set up water drainage and cleanup crew for Pithi ceremony (medium, 2027-02-21 08:30, 30 min)
  - Ensures quick slip-free cleanup of haldi paste and water.
- [f4] Confirm breakfast and fresh juice service for Pithi guests (low, 2027-02-21 08:45, 30 min)
  - Keeps guests refreshed during morning rituals.
- [f5] Book wedding mandap designer and floral decorator (urgent, 2027-01-10 18:00, 90 min)
  - Secures the central structural element for the Hast Melap ceremony.
- [f5] Book baraat brass band and vintage car for groom's procession (high, 2027-01-18 18:00, 60 min)
  - Secures lively grand arrival equipment and entertainment for the baraat.
- [f5] Coordinate varmala cold pyro and floral jaimalas (medium, 2027-02-15 18:00, 45 min)
  - Ensures fresh garlands and safe special effects for the garland exchange.
- [f5] Verify havan kund ventilation and seating around the mandap (high, 2027-02-21 15:00, 45 min)
  - Ensures ceremonial sacred fire smoke vents safely away from 700 guests.
- [f5] Brief coordinator on Hast Melap muhurat timing and kanyadaan rituals (high, 2027-02-21 16:00, 30 min)
  - Keeps the sacred muhurat synchronized with priest requirements.
- [f5] Finalize multi-cuisine grand buffet menu for 700 wedding guests (high, 2027-02-08 18:00, 60 min)
  - Locks down live food stations and dining flow for peak crowd.
- [f6] Book stage decor and lighting team for the Reception (high, 2027-01-18 18:00, 60 min)
  - Finalizes the formal stage backdrop for couple greetings and photos.
- [f6] Brief emcee and sound technician on reception running order (medium, 2027-02-19 18:00, 45 min)
  - Ensures smooth pacing for speeches, cake cutting, and couple entry.
- [f6] Set up queue management stanchions at reception greeting stage (medium, 2027-02-22 18:00, 30 min)
  - Maintains an orderly photo queue for 700 guests congratulating the newlyweds.
- [f6] Conduct final catering walkthrough and dessert counter inspection (medium, 2027-02-22 18:30, 30 min)
  - Guarantees banquet ready status before guests arrive.

## hinglish

_A description in mixed Hindi and English: understood, answered in English._

> Shaadi hai Jaipur mein, around 200 log. Pehle din mehendi aur sangeet, doosre din pheras aur vidaai. Baraat ke liye ghodi aur band chahiye, aur sabke liye rooms book karne hain.

Event: 2027-01-14 to 2027-01-15, today 2026-12-20.

- **Mehendi** (`f1`): 2027-01-14 11:00-15:00, Hotel Lawns, Jaipur
- **Sangeet** (`f2`): 2027-01-14 19:00-00:00, Banquet Hall, Jaipur
- **Baraat & Pheras** (`f3`): 2027-01-15 16:00-21:00, Courtyard / Mandap, Jaipur
- **Vidaai** (`f4`): 2027-01-15 21:30-22:30, Main Entrance, Jaipur

- [event] Block hotel rooms for 200 outstation guests (urgent, 2026-12-24 18:00, 120 min)
  - Peak tourist season in Jaipur requires early room booking.
- [f1] Book the mehendi artists and assistants (high, 2026-12-26 18:00, 60 min)
  - Enough artists are needed to cater to all guests on time.
- [f2] Book the DJ and sound equipment for sangeet (high, 2026-12-27 18:00, 45 min)
  - Sound and lights must be secured well ahead of time.
- [f3] Book the brass band, dhol players, and ghodi for baraat (high, 2026-12-28 18:00, 60 min)
  - Traditional ghodi and band are mandatory for the groom arrival.
- [event] Book the wedding photographer and videographer team (high, 2026-12-29 18:00, 90 min)
  - Needed across all two days of festivities.
- [f3] Book the pandit for the wedding rituals and pheras (high, 2026-12-30 18:00, 45 min)
  - Ensures the samagri list and auspicious timings are aligned.
- [event] Finalise catering menus for all meals with the venue (high, 2027-01-03 18:00, 90 min)
  - Menus must reflect authentic Rajasthani and popular event cuisines.
- [event] Confirm rooming list and check-in welcome desk setup (medium, 2027-01-08 18:00, 60 min)
  - Prevents chaos when 200 guests arrive in batches.
- [event] Finalise floral decor layouts for mehendi, sangeet, and mandap (medium, 2027-01-09 18:00, 90 min)
  - Decor vendor needs clear layouts for timely execution.
- [f3] Procure safas and stoles for the baraat procession (medium, 2027-01-10 18:00, 60 min)
  - Safas are required for the groom side guests.
- [f3] Reconfirm ghodi and brass band arrival time and route (medium, 2027-01-12 18:00, 30 min)
  - Avoids delays at the venue gate for the baraat.
- [f1] Set up seating, dry fruit platters, and canopies for mehendi (medium, 2027-01-14 09:30, 90 min)
  - Low seating and comfortable cushions must be ready before guests arrive.
- [f1] Verify arrival and setup of mehendi artists and cones (medium, 2027-01-14 10:30, 20 min)
  - Ensures bride can begin her mehendi on schedule.
- [f2] Test sound, stage lighting, and mic levels for sangeet performances (medium, 2027-01-14 17:30, 60 min)
  - Family performances require properly tested audio tracks.
- [f3] Ensure mandap setup, havan kund, and samagri are ready (urgent, 2027-01-15 15:00, 60 min)
  - Ritual items must be present before the pandit and couple arrive.
- [f3] Assemble garland exchange (jaimala) flower garlands (medium, 2027-01-15 15:30, 20 min)
  - Fresh jaimalas must be ready right after the baraat welcomes.
- [f4] Decorate the decorated departure car for vidaai (medium, 2027-01-15 20:30, 45 min)
  - Vehicle must be parked at the gate and ready before pheras conclude.
- [f4] Prepare puffed rice (khoi) and coconuts for vidaai rituals (low, 2027-01-15 21:00, 15 min)
  - Traditional departure ceremony requires specific offerings ready.

## offsite_singapore

_Not a wedding, and not in India: no wedding habits, Singapore time._

> Two-day offsite for 60 sales people at a Sentosa resort. Day one: kickoff talk, workshops, team dinner on the beach. Day two: awards and a half-day of team activities, buses back by 4 pm. Some people fly in from Jakarta and Manila.

Event: 2027-01-19 to 2027-01-20, today 2026-12-20.

- **Kickoff & Morning Keynote** (`f1`): 2027-01-19 09:30-12:30, Resort Ballroom
- **Breakout Workshops** (`f2`): 2027-01-19 14:00-17:30, Breakout Function Rooms
- **Beach Team Dinner** (`f3`): 2027-01-19 19:00-22:30, Resort Private Beachfront
- **Awards Ceremony & Breakfast** (`f4`): 2027-01-20 08:30-10:30, Resort Ballroom
- **Outdoor Team Building Activities** (`f5`): 2027-01-20 11:00-15:00, Resort Grounds & Lawn

- [event] Finalize room block contract with Sentosa resort (urgent, 2026-12-24 17:00, 60 min)
  - Secures 60 guest rooms and event venue spaces before peak season locks out.
- [event] Collect flight itineraries from Jakarta and Manila regional attendees (high, 2027-01-05 18:00, 90 min)
  - Required to organize Changi airport pick-up schedules and manifest.
- [event] Book chartered coach transfers between Changi Airport and Sentosa (high, 2027-01-08 15:00, 45 min)
  - Ensures seamless transfer for overseas participants arriving on Jan 18 and 19.
- [f4] Order customized trophies and certificates for sales award recipients (medium, 2027-01-08 17:00, 60 min)
  - Production and engraving lead times require early placement.
- [f1] Confirm AV staging and wireless mic setup for kickoff keynote (medium, 2027-01-10 16:00, 45 min)
  - Keynote requires dual screens, lapel mics, and clickers.
- [f5] Engage team building facilitator company for outdoor challenges (high, 2027-01-10 18:00, 60 min)
  - External facilitators need to prepare safety waivers and props for 60 participants.
- [f3] Agree on beach BBQ dinner menu and beverage package with catering team (medium, 2027-01-12 17:00, 45 min)
  - Must account for dietary requirements such as halal and vegetarian preferences.
- [f2] Arrange breakout room stationery, flipcharts, and markers (low, 2027-01-14 14:00, 30 min)
  - Required materials for sales group strategy sessions.
- [event] Confirm departure shuttle buses from Sentosa back to city and airport for 4 pm (high, 2027-01-15 16:00, 30 min)
  - Attendees need timely transfers after closing at 4 pm on day two.
- [f3] Finalize rain contingency plan and indoor holding space for beach dinner (high, 2027-01-16 12:00, 30 min)
  - Singapore weather requires an alternate indoor venue in case of sudden downpour.
- [event] Distribute offsite welcome pack and final agenda to all participants (medium, 2027-01-17 12:00, 40 min)
  - Prepares attendees with dress codes, schedules, and hotel check-in instructions.
- [f1] Test ballroom audio, presentation slides, and lighting with AV technician (urgent, 2027-01-19 08:30, 60 min)
  - Ensures no technical hiccups before executive presentations begin.
- [f1] Set up registration table and welcome delegate badge distribution (medium, 2027-01-19 08:45, 45 min)
  - Ensures all attendees are checked in and handed their event passes.
- [f2] Verify seating arrangements and audio equipment in breakout rooms (medium, 2027-01-19 13:30, 30 min)
  - Ensures workshop spaces are properly configured during the lunch turnaround.
- [f3] Inspect beachfront lighting, sound system, and seating setup (medium, 2027-01-19 18:00, 45 min)
  - Validates ambient lighting and music readiness before guest arrival.
- [f4] Set up awards stage, lectern, and display trophies (high, 2027-01-20 07:45, 45 min)
  - Arranges the presentation props and slide deck before morning breakfast ends.
- [f5] Inspect outdoor team activity lawn and brief first-aid station (high, 2027-01-20 10:15, 30 min)
  - Ensures hydration points, shade, and safety checks are in position before games begin.
- [event] Coordinate luggage storage and check-out coordination with resort concierge (medium, 2027-01-20 10:45, 30 min)
  - Rooms must be vacated before noon while attendees participate in team activities.
- [event] Supervise boarding of departure buses to airport and city (urgent, 2027-01-20 15:45, 45 min)
  - Ensures all regional delegates with evening flights depart strictly by 16:00.

## private_details

_Names, a phone number and an email in the description never reach the plan._

> Engagement ceremony at Hotel Lakeview, 120 guests, ring exchange at 7 pm. The caterer is Ramesh Gupta, call him on 98290 12345 or ramesh.gupta@example.com. Our photographer Sunita Rao comes at 5 pm.

Event: 2027-01-04 to 2027-01-04, today 2026-12-20.

- **Engagement Ceremony & Reception** (`f1`): 2027-01-04 18:00-22:30, Hotel Lakeview

- [event] Finalize guest list and track RSVPs for 120 guests (high, 2026-12-24 18:00, 60 min)
  - Accurate headcounts are necessary for seating and catering arrangements.
- [event] Send digital invitations to all guests (high, 2026-12-25 12:00, 45 min)
  - Guests need timely details regarding venue and timings.
- [event] Book hair and makeup artist for the couple and immediate family (medium, 2026-12-26 16:00, 45 min)
  - Artists must be reserved ahead to ensure on-time arrival before photo sessions.
- [f1] Finalize menu and dietary requirements with the caterer (high, 2026-12-27 15:00, 60 min)
  - Locks in live counters, appetizers, and main course for 120 people.
- [f1] Book sound system, microphones, and DJ or background music setup (medium, 2026-12-28 17:00, 45 min)
  - Clear audio is essential for the ring ceremony announcements and music.
- [f1] Finalize stage and floral decor plan with the decorator (high, 2026-12-29 14:00, 60 min)
  - Ensures the backdrop and ring exchange stage match the family's expectations.
- [f1] Confirm shot list and timeline with the photographer (medium, 2027-01-02 16:00, 30 min)
  - Aligns key couple portraits before guests arrive and covers the 7 PM ring exchange.
- [f1] Confirm final guest count with Hotel Lakeview and the caterer (urgent, 2027-01-02 12:00, 30 min)
  - Guarantees sufficient food prep and banquet chair layout for 120 people.
- [f1] Order the engagement cake and coordinate delivery time (medium, 2027-01-02 15:00, 30 min)
  - Ensures the cake is delivered safely to the venue before the ceremony.
- [f1] Inspect banquet hall setup and stage decor at Hotel Lakeview (high, 2027-01-04 15:30, 45 min)
  - Allows time to fix floral or lighting issues before vendors and guests arrive.
- [f1] Check AV equipment and test wireless microphones (high, 2027-01-04 16:30, 30 min)
  - Prevents feedback and technical glitches during the announcements.
- [f1] Receive and brief the photographer upon arrival (medium, 2027-01-04 17:00, 15 min)
  - Ensures couple portraits commence on schedule in the venue.
- [f1] Verify ring trays and ceremonial items are in place on stage (urgent, 2027-01-04 17:30, 15 min)
  - Ensures the rings and ritual essentials are staged and ready before 7 PM.
- [f1] Inspect buffet and welcome beverage counters with catering team (medium, 2027-01-04 17:45, 20 min)
  - Confirms welcome drinks and starters are ready as guests begin arriving.

## punjabi_wedding

_The main path: an empty plan, three days, several traditions and a weather hint._

> Punjabi wedding in Amritsar, about 400 guests, most from Delhi and Canada. Three days: mehendi and sangeet first, then the anand karaj at the gurdwara in the morning and the reception at the hotel at night. The family wants a dhol for the baraat and a jaggo the night before. Outdoor lawns at the hotel, December nights get cold.

Problems:

- First time: needed the repair

Event: 2027-02-03 to 2027-02-05, today 2026-12-20.

- **Mehendi** (`f1`): 2027-02-03 13:00-17:00, Hotel Lawns
- **Sangeet & Jaggo Night** (`f2`): 2027-02-03 19:00-00:00, Hotel Banquet Hall & Lawns
- **Haldi & Chooda Ceremony** (`f3`): 2027-02-04 09:30-12:30, Hotel Courtyard
- **Baraat & Anand Karaj** (`f4`): 2027-02-04 09:00-14:00, Gurdwara Sahib
- **Wedding Reception** (`f5`): 2027-02-05 19:30-01:00, Hotel Lawns

- [event] Block hotel room inventory for out-of-town guests (urgent, 2026-12-28 17:00, 120 min)
  - Essential to secure rooms early for 400 guests arriving from Delhi and Canada.
- [event] Book airport and railway station transfer fleet (high, 2027-01-10 18:00, 90 min)
  - Ensures seamless arrivals for NRI and domestic travelers in Amritsar.
- [event] Finalize guest arrival tracking sheet and room allocation (medium, 2027-01-25 18:00, 180 min)
  - Coordinates smooth check-in experiences with the hotel front desk.
- [event] Procure outdoor patio heaters and fire pits for cold evenings (high, 2027-01-18 16:00, 60 min)
  - Critical for outdoor lawn events due to severe chilly weather.
- [event] Assemble guest welcome hampers with shawls and dry fruits (medium, 2027-02-02 16:00, 120 min)
  - Keeps arriving guests comfortable and warmly greeted in their rooms.
- [f1] Book lead mehendi artist and assistant team (high, 2027-01-05 18:00, 60 min)
  - Multiple artists are required to cater to Canadian and Delhi relatives.
- [f1] Confirm vibrant Punjabi seating setup with bolsters and umbrellas (medium, 2027-01-20 17:00, 45 min)
  - Sets up the traditional daytime colorful lounge atmosphere.
- [f1] Check mehendi bangle and parandi stall arrangement (low, 2027-02-03 11:30, 30 min)
  - Ensures traditional giveaway favors are staged before guests arrive.
- [f1] Inspect high-tea and Amritsari chaat station counter setup (medium, 2027-02-03 12:00, 30 min)
  - Verifies live food stalls are operational prior to guest entry.
- [f2] Hire traditional Jaggo props, decorated pots, and light sticks (high, 2027-01-12 17:00, 60 min)
  - Essential props needed for the authentic pre-wedding night celebrations.
- [f2] Book sound, stage, and DJ setup with Punjabi music specialists (high, 2027-01-08 18:00, 90 min)
  - Crucial for running family dance performances and high-energy party.
- [f2] Coordinate family performance tracks with the DJ (medium, 2027-02-02 20:00, 60 min)
  - Prevents tech errors during scheduled dance sequences.
- [f2] Deploy patio blowers and heaters across the lawn area (urgent, 2027-02-03 17:30, 45 min)
  - Protects guests from outdoor freezing night temperatures.
- [f2] Ensure fresh batteries in Jaggo LED pots and distribute sticks (medium, 2027-02-03 18:30, 30 min)
  - Guarantees Jaggo procession runs smoothly after dark.
- [f3] Procure traditional kaleerein, chooda set, and raw milk for ceremony (high, 2027-01-28 18:00, 60 min)
  - Essential cultural items required for maternal uncle rituals.
- [f3] Set up marigold decor and low seating for morning rituals (medium, 2027-02-04 08:30, 45 min)
  - Ensures courtyard is prepped for turmeric application without staining venue.
- [f4] Confirm booking and permit at the Gurdwara Sahib (urgent, 2026-12-25 16:00, 90 min)
  - Mandatory to lock the date and slot for Anand Karaj recitation.
- [f4] Book dhol players and brass band for the baraat procession (high, 2027-01-14 17:00, 60 min)
  - Fulfills family request for a lively Punjabi baraat procession.
- [f4] Source head coverings and rumals for visiting guests (high, 2027-01-22 18:00, 45 min)
  - Required compliance for all guests entering the Gurdwara.
- [f4] Coordinate bus transportation from hotel to Gurdwara (high, 2027-02-01 18:00, 60 min)
  - Transfers all 400 guests punctually for the religious ceremony.
- [f4] Confirm Guru Ka Langar and Kada Prashad logistics with Gurdwara committee (medium, 2027-02-03 16:00, 30 min)
  - Ensures seamless community lunch serving for the wedding gathering before the event day.
- [f4] Assemble baraat at Gurdwara entrance and line up dhol players (urgent, 2027-02-04 08:45, 30 min)
  - Keeps the baraat start on schedule before the Milni.
- [f5] Book live band or vocal performance artist for reception (high, 2027-01-07 17:00, 90 min)
  - Provides classy evening entertainment for wedding reception.
- [f5] Finalize multi-cuisine banquet menu and bar inventory with caterer (high, 2027-01-16 18:00, 120 min)
  - Secures extensive food selection and liquor permits for 400 attendees.
- [f5] Set up carpeted pathways and stage heaters across the reception lawn (urgent, 2027-02-05 17:30, 90 min)
  - Crucial to combat severe cold for female guests in ethnic formal wear.
- [f5] Check stage floral installation and couple sofa placement (medium, 2027-02-05 18:30, 45 min)
  - Ensures the main photography backdrop is ready before couple entry.
- [f5] Brief banquet manager and bar team on grand couple entrance cue (medium, 2027-02-05 19:00, 30 min)
  - Coordinates cold pyros, spotlight, and champagne pouring seamlessly.

## south_indian_half_planned

_Half planned already: adds only what's missing and links tasks to existing functions._

> Tamil Brahmin wedding in Chennai, 250 guests. Muhurtham at 7:30 am on day two at the kalyana mandapam, so the priests and the nadaswaram team must be there by 6. Reception the evening before. Banana-leaf lunch after the muhurtham.

Problems:

- Valid: ProviderError: Gemini 504 DEADLINE_EXCEEDED: Deadline expired before operation could complete.

No draft: ProviderError: Gemini 504 DEADLINE_EXCEEDED: Deadline expired before operation could complete.

## vague_birthday

_A one-line description still gives a small, sensible draft._

> A birthday party.

Problems:

- Valid: ProviderError: Gemini 503 UNAVAILABLE: This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.

No draft: ProviderError: Gemini 503 UNAVAILABLE: This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.
