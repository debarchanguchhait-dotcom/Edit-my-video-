# KNOWSPHERE — Earth Stopped Spinning

This repository builds a documentary video in GitHub Actions using free Pixabay stock footage, FFmpeg, and Edge TTS narration.

## One-time setup

1. Create a free Pixabay API key from https://pixabay.com/api/docs/.
2. In this GitHub repository, open **Settings → Secrets and variables → Actions → New repository secret**.
3. Name the secret `PIXABAY_API_KEY` and paste the key as its value.
4. Open **Actions → Build KNOWSPHERE documentary → Run workflow**.

The workflow searches for a small set of relevant clips, generates narration, edits the footage to match the narration, and uploads the MP4 as an artifact. Open the completed workflow run and download the artifact named **KNOWSPHERE-documentary**.

## Important

- Pixabay's footage is free under its content license, subject to the license restrictions. The renderer records clip-page and contributor details in `output/footage_credits.txt`.
- Pixabay's API documentation asks developers not to perform systematic mass downloads. This project makes a small number of topic searches and downloads only one selected clip per topic.
- Pexels currently says new API key issuance is paused, so the automated version uses Pixabay.
- GitHub Actions can render the MP4, but it cannot silently transfer the finished file to your Android tablet. The artifact must be downloaded from the completed run.
- The output duration is determined by `script.txt`. A true 30-minute documentary needs a narration script of roughly 3,600–4,200 words at a measured documentary pace. Do not treat a shorter draft as a 30-minute video.
- GitHub-hosted runner and artifact usage is subject to GitHub's current plan limits.
