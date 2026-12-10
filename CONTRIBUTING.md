# Taking part

Four ways, smallest first.

## Name a toy

Most toys have only a number. Open an issue with the "Name a toy" form: the toy's address on the site and
the name you propose. A name should say something about how the toy moves or looks.

## Print one and say what happened

Nothing has been printed and rated yet, so this is the most useful thing anyone can do. Open an issue with
the "Report a print" form: which toy, the printer and material, the size of one cell, and what happened.
Did it go together, did it hold, was anything too tight or too loose, did a stick break, could the key turn.

## Run the search and send the results

1. Run a search (see the README). An hour finds something; a night finds more.
2. Save it: `python ml/scripts/save_contribution.py <the config> --by "Your Name"`. This writes one file in
   `contributions/` holding your best 300 designs.
3. Check it: `python ml/scripts/check_contribution.py contributions/<file>`.
4. Open a pull request that adds that one file and nothing else.

The pull request runs the same check. It measures your designs again from nothing: each must be a sound
design, must be proved captive, and must have the positions, door outcome, number of keys and route length
your file says. A design is its own proof, so nobody has to trust you and you do not have to trust us.

What happens next: designs that are new go into the catalogue, and a toy picked for the site carries "found
by" and the name you gave with `--by`. Use a name you are happy to see in public.

If you changed the search code to find your designs, send that change as its own pull request first. The
check measures with the code in this repository, not yours.

## Fix or extend the code

Small pull requests, one thing each, with a test. `python -m pytest` from `ml/` must pass. The code must run
on Windows and macOS. BurrTools is GPL: use it as a separate program to check against, and copy none of its
code.

Questions about what is proven and what is only found are welcome as issues; `docs/how-the-search-works.md`
is the place to start.
