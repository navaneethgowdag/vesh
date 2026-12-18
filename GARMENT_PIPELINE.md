# TailorBird garment pipeline

## 1. Existing model capabilities

The image checkpoint uses EfficientNet-B0 with nine classification heads. The separate ExtraTrees outfit ranker uses fixed top, bottom, footwear and optional outerwear slots. Its repository dataset contains 100,000 synthetic outfits. These scores do not establish accuracy on real wardrobes.

## 2. Retained predictions

Article type, master category and subcategory identify garments. Base colour, pattern, season and usage provide initial suggestions. Review can correct predictions before the item enters rotation.

## 3. Ignored attributes

Gender and age group remain in the checkpoint for compatibility and do not filter outfits. The review form omits them. Image confidence does not establish luxury status, price, brand, material, quality or waterproofing.

## 4. User confirmation

Single upload, batch item review and later corrections share GarmentReview. Users confirm type, colour, pattern, seasons, occasions and Daily Rotation or Luxury Clothing. Relevant items expose set status, included components, layer weight or water resistance.

## 5. Structure mappings

Garment rules in backend/app/services/garment_rules.py resolve specific articles before broad categories. Each complete recommendation also needs footwear.

| Garment | Required clothing |
| --- | --- |
| Shirt or other separate top | Compatible bottom |
| Dress, jumpsuit or complete coordinated set | No additional top or bottom |
| Suit jacket or other outerwear | A base outfit underneath |
| Kurta or kurti | Traditional or compatible western bottom |
| Sherwani | Traditional bottom |
| Dhoti | Compatible kurta or traditional shirt |
| Saree | Blouse unless included |
| Lehenga skirt | Blouse and dupatta unless included |

A complete suit, kurta-pajama set or lehenga set occupies one wardrobe slot. Optional accessories cannot fill required slots.

## 6. Occasion mappings

The application retains multiple canonical occasions. Only the ranker translates them to its six usage labels. Work, formal events and galas map to Formal. Weddings, receptions, engagements, festivals and cultural events map to Ethnic. Gym, running and sports map to Sports. Parties, birthdays and dates map to Party. Casual outings, dinner and family gatherings map to Smart Casual. The fallback is Casual. Collection eligibility is separate from this translation.

## 7. Recommendation changes

Filter owned items by readiness, availability, collection and occasion before assembling bounded combinations. Rank supported separates with 60% rules and 40% model score. Use rules alone for unsupported structures. Colour, pattern, weather and recent wear influence selection. Use the activity window when available. Missing weather supplies no temperature. Limit optional accessories to two.

Daily Fit reads today's weekly plan. Explore can save alternatives separately. Special calendar events can select luxury clothing automatically. Vault gaps are reported without borrowing daily items. Wear recording locks the relevant row and synchronizes history and calendar dates.

## 8. Storage and migration

No migration or re-upload is required. Structure and weather details use the existing analysis feature vector under verified_attributes.category_specific. Existing vault metadata and provenance store collection decisions. Legacy manual records without photos can remain eligible unless explicitly pending. Production records were not audited.

## 9. Verification

109 targeted backend tests passed with 26 warnings. Coverage included structure, mixed ranker batches, upload, review, ownership isolation, weather, colour, rotation, saved outfits, Vault, calendar, wear history, planner persistence and migration checks. TypeScript, Vite production build, Ruff undefined-name checks and git diff whitespace checks passed.

The new photo test uses existing WebP files with local S3 emulation and mocked batch dispatch. An earlier run of an existing model test created a solid-colour in-memory image fixture. That test was excluded from the final run. No generated image assets were added.

## 10. Remaining limitations

The full suite is unverified. A separate test imports the missing app.services.recommendation_ml_service module. Some legacy SQLite fixtures produce multiple analysis rows for a one-to-one relationship. Live storage, background worker delivery and browser flows were not verified end to end. The legacy unscoped API can return partial separates marked non-wearable when shoes are absent. Scoped recommendations require complete outfits. Search is bounded and may omit combinations in large wardrobes.

## 11. Retraining

No retraining is needed for these rules or review fields. Learned ranking for traditional garments, sets and full-body outfits would require representative examples, a revised slot schema and independent validation. Checkpoints were preserved.

## Profile-aware planning and production rollout

Registration sets up the account. Onboarding supplies work mode, occupation, weekly activities, dress codes, colors and style choices. My Account allows changing individual days later. Daily and weekly recommendations share the routine resolver. Explicit calendar events override routine defaults. Disconnected Google events and cancelled events are ignored. Work at home, office and workouts have separate contexts.

Office outfits use the day's dress code and avoid unconfirmed party, athletic and ceremonial items. Declared traditional preferences and explicitly confirmed office garments are respected. A compatible unused shirt or one-piece takes precedence over changing shoes. Plans generated with the previous fingerprint refresh on the next planner request while preserving accepted and worn days.

### Existing Amazon Linux hosts

The templates in deploy/amazon-linux come from the two-host deployment. Use the setup scripts for initial provisioning only. They assume Amazon Linux, ec2-user, /opt/vesh and a separately configured HTTPS termination. Keep backend/.env private on the backend host. Never copy it to the frontend.

For an existing installation with dependencies installed, fast-forward each clean main checkout to the reviewed release. From /opt/vesh run the corresponding command with the same full commit hash on both hosts, backend first.

```bash
bash deploy/amazon-linux/release.sh backend "$RELEASE_SHA"
bash deploy/amazon-linux/release.sh frontend "$RELEASE_SHA"
```

The update preserves existing Nginx and TLS configuration. Confirm API readiness, both systemd units and the published frontend bundle. Smoke-test one upload and one batch, then regenerate an unlocked office week. To roll back, deploy a reviewed revert on main through the same steps.

The worker and API share an owner-only cache for optimized wardrobe uploads on the backend host. An entry is consumed once, checked against the stored checksum and ignored after 30 minutes. Staging prunes old entries and limits the queue to about 128 files. Missing or expired entries fall back to B2. The handoff does not restore delivery of stored images when B2 denies downloads. Check the provider's bandwidth and transaction caps before retrying those jobs.
