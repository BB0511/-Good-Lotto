name: update-lotto
on:
  schedule:
    - cron: '0 1 * * 0,1'
  workflow_dispatch:
permissions:
  contents: write
jobs:
  update:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: python3 update.py
      - run: |
          git config user.name "lotto-bot"
          git config user.email "bot@users.noreply.github.com"
          git add data.js
          git diff --cached --quiet || (git commit -m "update lotto" && git push)
