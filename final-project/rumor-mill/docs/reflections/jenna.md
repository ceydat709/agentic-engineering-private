# Reflection — Jenna Cai

## Which human correction most changed the system?

During the demo prep, I made readable node text the priority for the projector. Our frontend notes recorded a held-out AVeriTeC run with 14 evidence items. The report was readable, but the graph tried to fit the entire evidence column in the viewport, which shrank the labels. Someone watching the demo needed to be able to read the passage we were discussing. Grouping duplicate sources was a separate task we could leave open.

I changed the initial fit and the Fit View button to stop at 100% zoom. That means a tall graph can extend past the viewport at first. The presenter can pan through it at full size and can still zoom out manually to show how the whole investigation is connected.

## How did the harness preserve it?

I added a Playwright test that plays the recorded sample at 1280 × 720. It checks the zoom after replay reaches a verdict, uses the zoom-out button to go below 100%, then clicks Fit View and checks that the graph returns to at least 100%. That covers both paths that used to shrink the graph while preserving the option to zoom out manually. The sample makes the check repeatable without a model key or a fresh retrieval run. All four browser tests passed on the Mac, including the existing test that compares the live and saved graphs after a forced disconnect.
