-- Private bucket for previews, covers and (briefly) Instagram masters.
-- Object keys start with the video id: <video_id>/v<version>/preview.mp4
insert into storage.buckets (id, name, public) values ('media', 'media', false)
  on conflict (id) do nothing;

create policy "owner reads own media" on storage.objects for select to authenticated
  using (bucket_id = 'media' and exists (
    select 1 from public.videos v
    where v.id::text = split_part(name, '/', 1) and v.owner = auth.uid()));
