# Old-car video backlog — worker instructions (Abdulla, 16 Dec 2026)

Abdulla approved: every older car (album posted before 16 Dec, no video) gets
(1) a video in the approved Maybach style and (2) a repost of the same album, at its OLD price,
with the video posted 30 minutes after the album on every platform. None are sold.

Manifest: `backlog/old-cars.json` (fields: n, car, slug, caption, price_aed, canva_id, canva_pages,
post_date, album_time, video_time, batch). Repo: EPIX-CARS/EPIX-CARS-epix-videos, branch main,
local clone /home/claude/epix-cars-epix-videos.

For each car of your batch, in manifest order:

1. **Export** the Canva design: `mcp__Canva__export-design` design_id=canva_id,
   format {"type":"jpg","quality":92}, user_intent "export EPIX album pages for video",
   model_info {"model":"claude-opus-5-5"}. The result lists one URL per page, in page order.
2. **Download** each URL with `curl -s -m 60 -o albums/<slug>/pNN.jpg '<url>'` (NN = 01, 02 …).
   Check: number of files == canva_pages, each is a JPEG ~1080 px wide.
3. **Check page 1** visually (make a 400 px wide copy in the scratchpad and Read it): it must be
   this car and show price_aed. If it is the wrong car or a different price, do NOT schedule that
   car; report it.
4. **Render**: `python3 tools/make_reel.py videos/<slug>.mp4 albums/<slug>/p*.jpg`.
   If the file is over 19.5 MB, re-encode: `ffmpeg -i in -c:v libx264 -preset veryfast -b:v 3000k
   -maxrate 3400k -bufsize 6000k -pix_fmt yuv420p -c:a copy -movflags +faststart out`.
5. **Push**: `git add albums/<slug> videos/<slug>.mp4 && git commit -m "Backlog: <car> album + video"`
   then `git pull --rebase -q origin main && git push -q origin main` (retry pull/push if rejected —
   another worker pushes to the same branch). Take the commit sha (`git rev-parse HEAD`).
   Raw base: `https://raw.githubusercontent.com/EPIX-CARS/EPIX-CARS-epix-videos/<sha>/`.
   Confirm one page and the video return HTTP 200 with curl before scheduling.
6. **Schedule in Metricool** with `mcp__Metricool_Social_Media_Management__createScheduledPost`,
   blogId "7820661", timezone Asia/Dubai. Two posts per car, each covering all three networks
   (providers facebook, instagram, tiktok), draft false, autoPublish true:
   - **Album** at post_date + album_time (+04:00): media = the page raw URLs in order;
     text = caption exactly as in the manifest, EXCEPT the contact block: whatever WhatsApp/phone/
     email/wa.me line(s) it has are replaced by exactly these two lines, in this order:
     `📲 WhatsApp 058 165 6000` and `✉️ sales@epixcars.com` (keep the 📍 location line if present);
     facebookData {"type":"POST"}; instagramData {"type":"POST","isAiGenerated":false};
     tiktokData {"privacyOption":"PUBLIC_TO_EVERYONE","title":"<short car name> · <price> AED",
     "autoAddMusic":true,"photoCoverIndex":0}.
   - **Video** at post_date + video_time: media = [raw URL of videos/<slug>.mp4];
     text = same caption but the line that starts with "Swipe" replaced by
     `Watch the full walkaround 🎬` (if there is no such line, insert it as the 3rd line);
     facebookData {"type":"REEL"}; instagramData {"type":"REEL","showReelOnFeed":true,
     "isAiGenerated":false}; tiktokData {"privacyOption":"PUBLIC_TO_EVERYONE",
     "title":"<short car name> · <price> AED","autoAddMusic":false}.
   Never schedule anything not in your batch. Never edit or delete other posts.
7. Append a line per car to `backlog/scheduled-batch<N>.json` (your own file only):
   {"n","slug","album_post_id","video_post_id","post_date","album_time","video_time","commit"}.
   Commit and push that file at the end.

Report: a table per car (n, car, date, album time, video time, album id, video id, OK/problem) and
any problem verbatim. Keep it compact.
