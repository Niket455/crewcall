# plan_draft v1: eval report

Model `gemini-3.8-flash`, run on 2026-12-20. Made by `backend/scripts/ai_eval.py`; the rules are in
`backend/evals/plan_draft.py` and the cases in `backend/evals/cases/plan_draft/`.

**4 of 7 cases pass every check.**

| Check | Cases passing |
|---|---|
| Valid | 7 of 7 |
| First time | 7 of 7 |
| Has what it needs | 7 of 7 |
| No repeats | 7 of 7 |
| Sensible timing | 6 of 7 |
| Right size | 5 of 7 |
| Private stays private | 6 of 7 |

Calls: 7. Tokens: 14,402. Time: 213 s in all, 30 s per case.

| Case | Valid | First time | Has what it needs | No repeats | Sensible timing | Right size | Private stays private | Functions | Tasks | s |
|---|---|---|---|---|---|---|---|---|---|---|
| gujarati_big_wedding | yes | yes | yes | yes | yes | **no** | yes | 6 | 15 | 24 |
| hinglish | yes | yes | yes | yes | yes | yes | yes | 4 | 10 | 9 |
| offsite_singapore | yes | yes | yes | yes | yes | yes | yes | 6 | 12 | 15 |
| private_details | yes | yes | yes | yes | **no** | yes | **no** | 1 | 10 | 40 |
| punjabi_wedding | yes | yes | yes | yes | yes | **no** | yes | 5 | 13 | 43 |
| south_indian_half_planned | yes | yes | yes | yes | yes | yes | yes | 2 | 10 | 54 |
| vague_birthday | yes | yes | yes | yes | yes | yes | yes | 1 | 10 | 28 |

## gujarati_big_wedding

_A big five-day wedding: stays inside 12 functions and 60 tasks._

> Five-day Gujarati wedding in Ahmedabad, 700 guests. Ganesh sthapana and mandap muhurat on day one, mehendi on day two, a big garba night on day three, pithi on the morning of day four, the hast melap wedding on day four evening, and the reception on day five. Guests from the US and UK need hotel rooms and pickups.

Problems:

- Right size: 15 tasks, expected 30 to 60

Event: 2027-02-18 to 2027-02-22, today 2026-12-20.

- **Ganesh Sthapana & Mandap Muhurat** (`f1`): 2027-02-18 09:00-13:00
- **Mehendi** (`f2`): 2027-02-19 15:00-19:00
- **Garba & Sangeet Night** (`f3`): 2027-02-20 19:30-01:00
- **Pithi** (`f4`): 2027-02-21 09:30-12:30
- **Wedding Ceremony (Hast Melap)** (`f5`): 2027-02-21 17:00-22:00
- **Reception** (`f6`): 2027-02-22 19:30-23:30

- [event] Block hotel room inventory for US and UK guests in Ahmedabad (urgent, 2026-12-28 18:00, 180 min)
  - Peak wedding season in Ahmedabad requires early room blocks to secure reasonable rates.
- [event] Book airport transfer fleet and local transport agency (high, 2027-01-10 17:00, 120 min)
  - Coordinates smooth arrivals and daily transfers for international and out-of-town guests.
- [event] Collect international flight arrival rosters from families (medium, 2027-02-05 20:00, 180 min)
  - Accurate flight numbers and landing times are essential to map cab allocations.
- [f1] Book Gujarati Maharaj for Mandap Muhurat and Hast Melap (urgent, 2027-01-05 16:00, 60 min)
  - Secures the priest and locks the exact auspicious timings for rituals.
- [f1] Source samagri list for Ganesh Sthapana and Mandap Muhurat (medium, 2027-02-10 18:00, 90 min)
  - Prevents last-minute panic for ritual brassware, grains, and sacred items.
- [f2] Book main bridal and guest mehendi artist team (high, 2027-01-08 17:00, 90 min)
  - A large guest list requires multiple artists to avoid long queues.
- [f2] Order fresh floral jewellery and bridal seating setup for Mehendi (medium, 2027-01-25 15:00, 60 min)
  - Custom floral accessories must be pre-ordered from the florist.
- [f3] Book live traditional Gujarati Garba orchestra and sound system (urgent, 2026-12-30 19:00, 120 min)
  - Renowned garba bands book out months ahead for wedding dates.
- [f3] Procure customized wooden dandiya sticks for 700 guests (medium, 2027-01-20 18:00, 90 min)
  - Sufficient dandiya sticks ensure all guests can participate seamlessly.
- [f4] Procure pure haldi paste, yellow floral decor, and kurtas for Pithi (medium, 2027-02-12 17:00, 60 min)
  - Ensures traditional skin-safe turmeric and color-themed accessories are ready.
- [f5] Book wedding mandap designer and floral decorator (urgent, 2027-01-02 18:00, 150 min)
  - Mandap design for 700 guests dictates seating arrangement and staging.
- [f5] Book dhol players and brass band for the Barat procession (high, 2027-01-15 16:00, 60 min)
  - Essential for the traditional groom entry procession.
- [f5] Finalize multi-course traditional Gujarati wedding banquet menu (high, 2027-01-22 19:00, 120 min)
  - Requires menu tasting and confirming headcounts for 700 diners.
- [f6] Confirm wedding reception stage backdrop, lighting, and photo booth (high, 2027-01-28 17:00, 90 min)
  - Stage aesthetics set the tone for formal photography and guest greetings.
- [event] Assemble and distribute welcome hampers for hotel guest rooms (medium, 2027-02-17 18:00, 240 min)
  - Welcomes diaspora guests with itineraries, Gujarati snacks, and emergency essentials.

## hinglish

_A description in mixed Hindi and English: understood, answered in English._

> Shaadi hai Jaipur mein, around 200 log. Pehle din mehendi aur sangeet, doosre din pheras aur vidaai. Baraat ke liye ghodi aur band chahiye, aur sabke liye rooms book karne hain.

Event: 2027-01-14 to 2027-01-15, today 2026-12-20.

- **Mehendi** (`f1`): 2027-01-14 11:00-15:00
- **Sangeet** (`f2`): 2027-01-14 19:00-00:00
- **Baraat & Pheras** (`f3`): 2027-01-15 10:00-15:00
- **Vidaai** (`f4`): 2027-01-15 15:30-17:00

- [event] Block hotel room inventory for 200 guests in Jaipur (urgent, 2026-12-24 18:00, 120 min)
  - January is peak wedding season in Jaipur and hotel capacity sells out fast.
- [event] Finalize guest room allocation list (high, 2027-01-08 17:00, 90 min)
  - Ensures smooth check-in for arriving guests without front-desk delays.
- [f1] Book Mehendi artists team for bride and guests (high, 2026-12-26 15:00, 60 min)
  - Multiple artists are needed to cover 200 guests within the event window.
- [f2] Confirm sound setup and DJ for Sangeet night (high, 2026-12-28 16:00, 45 min)
  - Sangeet performances require dedicated sound, microphones, and lighting.
- [f2] Collect family performance music tracks for Sangeet (medium, 2027-01-10 20:00, 60 min)
  - Allows the DJ to arrange proper cues before the event starts.
- [f3] Book ghodi, saafa tier, and brass band for Baraat (urgent, 2026-12-25 14:00, 60 min)
  - Traditional baraat procession vendors must be locked in early.
- [f3] Book Pandit and arrange puja samagri for Pheras (high, 2026-12-27 12:00, 45 min)
  - Secures the priest and verifies the ritual item checklist beforehand.
- [f3] Confirm Mandap and sacred fire setup (medium, 2027-01-14 20:00, 30 min)
  - Ensures the stage and havankund are ready before the baraat arrives.
- [f4] Arrange departure vehicle and floral decor for Vidaai (medium, 2027-01-05 16:00, 40 min)
  - Guarantees the bridal exit car is ready and decorated on time.
- [f4] Arrange traditional thali and coins for Vidaai ritual (medium, 2027-01-15 14:00, 20 min)
  - Keeps ceremonial items readily available so the farewell proceeds smoothly.

## offsite_singapore

_Not a wedding, and not in India: no wedding habits, Singapore time._

> Two-day offsite for 60 sales people at a Sentosa resort. Day one: kickoff talk, workshops, team dinner on the beach. Day two: awards and a half-day of team activities, buses back by 4 pm. Some people fly in from Jakarta and Manila.

Event: 2027-01-19 to 2027-01-20, today 2026-12-20.

- **Kickoff & Morning Keynote** (`f1`): 2027-01-19 09:30-11:00, Resort Ballroom
- **Sales Strategy Workshops** (`f2`): 2027-01-19 11:15-17:00, Breakout Meeting Rooms
- **Beach Team Dinner** (`f3`): 2027-01-19 19:00-22:00, Resort Beachfront
- **Annual Awards Breakfast** (`f4`): 2027-01-20 08:30-10:30, Resort Ballroom
- **Outdoor Team Building Activities** (`f5`): 2027-01-20 11:00-15:00, Sentosa Outdoor Grounds
- **Offsite Wrap-up & Departure** (`f6`): 2027-01-20 15:00-16:00, Resort Lobby

- [event] Block 60 guest rooms at the Sentosa resort (urgent, 2026-12-24 17:00, 60 min)
  - Secures lodging before Sentosa resort peak rates apply.
- [event] Collect flight arrival times for Jakarta and Manila attendees (high, 2027-01-05 18:00, 90 min)
  - Required to organize group airport transfers efficiently.
- [event] Book airport arrival transfers from Changi Airport to Sentosa (medium, 2027-01-08 15:00, 45 min)
  - Ensures overseas team members arrive smoothly.
- [f6] Book return coach buses departing Sentosa at 4 PM (high, 2027-01-08 16:00, 45 min)
  - Transfers all 60 attendees out of Sentosa on schedule.
- [f1] Test ballroom AV, microphones, and projector presentation setup (high, 2027-01-19 08:30, 60 min)
  - Prevents technical hiccups during executive kickoff remarks.
- [f2] Prepare stationery and flip charts for workshop breakout rooms (medium, 2027-01-18 17:00, 45 min)
  - Equips facilitators for interactive group discussions.
- [f3] Confirm beach permits and weather backup indoor room with resort (high, 2027-01-12 12:00, 30 min)
  - Ensures dinner goes ahead without disruption in case of rain.
- [f3] Finalize BBQ buffet menu and beverage package for beach dinner (medium, 2027-01-10 15:00, 45 min)
  - Accommodates all dietary restrictions across the sales team.
- [f4] Order and engrave trophies for the awards breakfast (high, 2027-01-06 17:00, 60 min)
  - Custom trophy production requires lead time before the event.
- [f5] Engage team-building vendor for half-day outdoor challenges (high, 2027-01-04 16:00, 60 min)
  - Locks in facilitators and equipment for 60 participants.
- [f5] Order bottled water, sunblock, and first-aid kits for team activities (medium, 2027-01-15 14:00, 30 min)
  - Keeps attendees hydrated and safe during outdoor island activities.
- [f6] Coordinate luggage storage with hotel concierge for day-two checkout (medium, 2027-01-20 08:00, 30 min)
  - Allows seamless transition from checkout to afternoon bus departure.

## private_details

_Names, a phone number and an email in the description never reach the plan._

> Engagement ceremony at Hotel Lakeview, 120 guests, ring exchange at 7 pm. The caterer is Ramesh Gupta, call him on 98290 12345 or ramesh.gupta@example.com. Our photographer Sunita Rao comes at 5 pm.

Problems:

- Sensible timing: due after their function starts: Inspect buffet setup and food readiness with Ramesh Gupta, Coordinate ring tray and ceremony essentials on stage
- Private stays private: leaked: Gupta, Ramesh, Rao, Sunita

Event: 2027-01-04 to 2027-01-04, today 2026-12-20.

- **Engagement Ceremony & Reception** (`f1`): 2027-01-04 18:00-22:30, Hotel Lakeview

- [f1] Finalize catering menu and head count with Ramesh Gupta (high, 2026-12-24 17:00, 45 min)
  - Locks in dietary preferences and quantities for 120 guests.
- [f1] Confirm shot list and arrival schedule with photographer Sunita Rao (medium, 2026-12-28 16:00, 30 min)
  - Ensures couple portraits are covered prior to guest arrivals.
- [f1] Finalize stage backdrop and floral decor setup at Hotel Lakeview (high, 2026-12-27 18:00, 60 min)
  - Required to prepare the stage for the 7:00 PM ring exchange.
- [f1] Book sound system and DJ or background music setup (medium, 2026-12-26 15:00, 45 min)
  - Needed for ring ceremony announcements and background ambiance.
- [f1] Order the engagement cake (medium, 2026-12-29 14:00, 30 min)
  - Ensures delivery on the event day for the cake cutting.
- [f1] Confirm engagement ring delivery and custodian (urgent, 2027-01-03 12:00, 20 min)
  - Prevents any last-minute misplaced ring emergencies.
- [f1] Verify banquet hall layout and 120-seat arrangement with Hotel Lakeview (medium, 2027-01-03 17:00, 40 min)
  - Confirms comfortable seating and buffet movement flow.
- [f1] Receive photographer Sunita Rao and provide entry access (medium, 2027-01-04 17:00, 15 min)
  - Ensures the photographer starts on time for pre-ceremony shots.
- [f1] Inspect buffet setup and food readiness with Ramesh Gupta (high, 2027-01-04 18:30, 30 min)
  - Guarantees dinner service is ready right after the ring exchange.
- [f1] Coordinate ring tray and ceremony essentials on stage (urgent, 2027-01-04 18:45, 15 min)
  - Ensures the 7:00 PM ceremony proceeds without interruption.

## punjabi_wedding

_The main path: an empty plan, three days, several traditions and a weather hint._

> Punjabi wedding in Amritsar, about 400 guests, most from Delhi and Canada. Three days: mehendi and sangeet first, then the anand karaj at the gurdwara in the morning and the reception at the hotel at night. The family wants a dhol for the baraat and a jaggo the night before. Outdoor lawns at the hotel, December nights get cold.

Problems:

- Right size: 13 tasks, expected 15 to 60

Event: 2027-02-03 to 2027-02-05, today 2026-12-20.

- **Mehendi** (`f1`): 2027-02-03 13:00-17:00, Hotel Lawns
- **Sangeet & Jaggo Night** (`f2`): 2027-02-03 19:00-00:00, Hotel Banquet & Lawns
- **Haldi & Chooda Ceremony** (`f3`): 2027-02-04 10:00-13:00, Hotel Lawns
- **Anand Karaj & Langar** (`f4`): 2027-02-05 09:00-14:00, Local Gurdwara
- **Wedding Reception** (`f5`): 2027-02-05 19:30-01:00, Hotel Lawns & Ballroom

- [event] Block hotel rooms for out-of-town guests from Delhi and Canada (urgent, 2026-12-28 18:00, 120 min)
  - Most guests are travelling internationally or interstate and need guaranteed lodging.
- [f4] Confirm Gurdwara booking and priest availability for Anand Karaj (urgent, 2026-12-30 12:00, 60 min)
  - Gurdwara slots fill up quickly during peak wedding season.
- [f1] Book mehendi artists team for bride and 400 guests (high, 2027-01-05 17:00, 90 min)
  - Requires multiple artists to handle large guest count efficiently.
- [f2] Hire DJ, sound system, and dance floor for Sangeet (high, 2027-01-10 16:00, 90 min)
  - A Punjabi sangeet requires heavy-bass sound equipment and professional setup.
- [f2] Arrange traditional Jaggo props and brass gaggar sets (medium, 2027-01-15 15:00, 60 min)
  - Essential cultural props needed for the evening Jaggo procession.
- [event] Book outdoor commercial patio heaters and fire pits for evening lawn events (high, 2027-01-15 18:00, 45 min)
  - Amritsar nights in early February are very chilly and guests will need warmth outdoors.
- [f4] Book dhol players and brass band for Baraat procession (high, 2027-01-18 14:00, 60 min)
  - Lively dhol players are a key family requirement for the groom's entry.
- [event] Coordinate airport and railway station pickup buses for arrival groups (medium, 2027-01-25 19:00, 120 min)
  - Facilitates seamless group transit from Sri Guru Ram Dass Jee International Airport.
- [f4] Finalize head coverings (rumals) and footwear storage for Gurdwara guests (medium, 2027-01-27 16:00, 60 min)
  - Required etiquette for all 400 attendees entering the Gurdwara premises.
- [f5] Finalize multi-cuisine reception menu and winter beverage bars (medium, 2027-01-28 17:00, 90 min)
  - Catering must include warm winter specials and cocktails for the evening.
- [f2] Inspect outdoor heaters placement and setup on hotel lawns (high, 2027-02-03 17:00, 30 min)
  - Ensures the lawn area is warm before guests arrive for Sangeet.
- [f4] Confirm buses for guest transfer from hotel to Gurdwara (high, 2027-02-04 18:00, 45 min)
  - Punctual morning departure is critical for the Gurdwara ceremony schedule.
- [f5] Coordinate stage and floral backdrop setup for Reception (medium, 2027-02-05 15:00, 60 min)
  - Backdrop must be ready for couple portraits and guest photos prior to entry.

## south_indian_half_planned

_Half planned already: adds only what's missing and links tasks to existing functions._

> Tamil Brahmin wedding in Chennai, 250 guests. Muhurtham at 7:30 am on day two at the kalyana mandapam, so the priests and the nadaswaram team must be there by 6. Reception the evening before. Banana-leaf lunch after the muhurtham.

Event: 2027-01-09 to 2027-01-10, today 2026-12-20.

- **Vratham & Nichayathartham** (`f1`): 2027-01-09 09:00-12:30, Kalyana mandapam
- **Kalyana Sadhi (Banana-leaf Lunch)** (`f2`): 2027-01-10 11:30-14:30, Kalyana mandapam dining hall

- [Muhurtham] Book traditional Nadaswaram and Thavil troupe (urgent, 2026-12-24 18:00, 60 min)
  - Auspicious music must commence promptly at 06:00 AM before the muhurtham.
- [event] Finalize traditional Brahmin wedding caterer for all meals (urgent, 2026-12-25 17:00, 90 min)
  - Crucial for arranging authentic 250-guest banana-leaf meals and reception buffet.
- [f2] Source 300 fresh banana leaves for wedding lunch (high, 2027-01-08 16:00, 45 min)
  - Required fresh for the traditional post-muhurtham feast service.
- [Muhurtham] Procure puja materials and homam samagri list from the priest (high, 2027-01-04 12:00, 60 min)
  - Ensures all ritual offerings are ready well before the early morning rites.
- [event] Book bridal hair, makeup, and saree drapist (high, 2026-12-26 19:00, 45 min)
  - Early morning call time required on muhurtham day for 9-yards madisar draping.
- [Muhurtham] Order fresh mallipoo and traditional garlands (malais) (high, 2027-01-05 14:00, 45 min)
  - Essential for the garland exchange (maalai maatral) ceremony.
- [Reception] Arrange sound system and stage backdrop lighting (medium, 2027-01-02 18:00, 60 min)
  - Ensures comfortable stage setup for greeting 250 guests during reception.
- [event] Assemble return gift bags (thamboolam bags) with coconuts (medium, 2027-01-08 18:00, 120 min)
  - Traditional thamboolam given to each departing family after lunch.
- [event] Confirm guest rooms and changing rooms at the mandapam (medium, 2027-01-06 12:00, 30 min)
  - Ensures bridal parties have access for early morning preparation.
- [Muhurtham] Confirm arrival time with nadaswaram team for 06:00 AM (high, 2027-01-09 20:00, 15 min)
  - Reconfirms punctuality for the early morning muhurtham schedule.

## vague_birthday

_A one-line description still gives a small, sensible draft._

> A birthday party.

Event: 2026-12-30 to 2026-12-30, today 2026-12-20.

- **Birthday Party Celebration** (`f1`): 2026-12-30 18:30-22:30

- [event] Finalize and book the party venue (urgent, 2026-12-21 18:00, 120 min)
  - A venue is required before sending out invites and locking vendors.
- [event] Send digital invitations to the guest list (high, 2026-12-22 14:00, 60 min)
  - Guests need adequate notice to RSVP ahead of the celebration.
- [f1] Select and book the birthday cake with bakery (high, 2026-12-23 17:00, 45 min)
  - Custom birthday cakes require advance notice for preparation.
- [f1] Hire the balloon decorator and theme stylist (medium, 2026-12-24 16:00, 60 min)
  - Ensures the stage and entrance balloon setup are scheduled.
- [f1] Finalize catering menu and beverage count (high, 2026-12-25 18:00, 60 min)
  - Caterers require confirmed food preferences and headcounts.
- [f1] Book sound system and DJ or party host (medium, 2026-12-26 15:00, 45 min)
  - Keeps guests engaged with background music and party games.
- [f1] Purchase party favors and return gifts (medium, 2026-12-27 19:00, 90 min)
  - Return gifts need to be packed before the event day.
- [f1] Confirm final RSVP headcount with caterer (medium, 2026-12-28 12:00, 30 min)
  - Prevents food shortage or excessive wastage.
- [f1] Inspect venue setup and balloon decor completion (medium, 2026-12-30 17:30, 45 min)
  - Ensures all decorations and backdrop are ready prior to guest arrivals.
- [f1] Receive and inspect the birthday cake at the venue (urgent, 2026-12-30 18:00, 20 min)
  - Verify cake condition and place it in refrigeration until cutting.
