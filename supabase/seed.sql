-- Run once after you sign in for the first time (replace the email).
-- Creates your settings row and the three channels.
with me as (select id from auth.users where email = 'YOUR_EMAIL@example.com')
insert into settings(owner) select id from me on conflict do nothing;

with me as (select id from auth.users where email = 'YOUR_EMAIL@example.com')
insert into channels(owner, slug, name, brand, platform, made_for_kids, posts_per_week)
select id, x.slug, x.name, x.brand::brand_kind, x.platform::platform, x.kids, x.ppw::jsonb from me,
  (values
    ('whywedo-yt', 'Why We Do', 'psychology', 'youtube', false, '{"short":2,"long":0.5}'),
    ('whywedo-ig', 'Why We Do', 'psychology', 'instagram', false, '{"reel":3}'),
    ('pebblepatch-yt', 'Pebble Patch', 'baby', 'youtube', true, '{"song":0}')
  ) as x(slug, name, brand, platform, kids, ppw)
on conflict (slug) do nothing;
