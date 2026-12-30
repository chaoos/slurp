# Changelog

slurp and its Windows helper share one version number. Beta: settings, link
formats and the helper may still change between versions (a link from one
version may need the helper of the same version).

## Unreleased

**Before you update, quit slurp** (`q`), and start it again afterwards. One that runs on takes what it has not opened
yet, a dialog for example, from the new files, and ended with an error at a click, with its shells, links and drives. The
window behind **⬆** says so now; in 0.9.0 and 0.10.0 it says that the update changes nothing in the running slurp. See
[Running and updating](install.md#later-running-and-updating).

- **slurp on your phone.** **Open on a phone…** (☰ menu, in the terminal and in the web UI) shows a QR code: scan it
  with the phone's camera, type the number the phone shows, and the phone is signed in to this slurp until you
  **Remove** it there. It goes through Tailscale, at an address that stays, also after slurp was quit and started again;
  added to the home screen it opens in a window of its own. While a phone is signed in slurp opens its way in by itself
  when it starts; without one nothing listens, as before. See [slurp on your phone](remote/phone.md).
- **The web UI on a phone**: every view and every dialog fits its screen. The page was up to 583 pixels wide on a screen
  of 390, with buttons beyond its edge. See [On a phone](remote/web-ui.md#on-a-phone).
    - Lists have two lines for each row instead of a row of columns. The buttons of a dialog are always in view. A log or
      a directory's list fills the screen and is all that scrolls. A finger moves no tab: it swipes their row. A path that
      is too long shows its end, which says which one it is.
    - A view or a dialog that is pulled down loads again, as in any app there; its Reload button is not shown.
    - A terminal has the keys that a phone's keyboard lacks (Esc, Tab, Ctrl, ^C, the arrows), Paste and Copy; a finger
      scrolls it; while the keyboard is there it has all the room that is left. What is typed with an Android keyboard is
      there letter by letter (a word came with the space after it, so `q` alone did not leave `less`; in Firefox some
      keyboards' words of one letter came twice), and a backspace into a word, or a word that the keyboard corrects, is in
      the terminal what it is on the phone.
    - Copy works on an iPhone (Safari lets a page write to the clipboard only during the tap), and a Globus folder of a
      transfer opens there.
- **The web UI: a page that was away** (a locked phone, a computer that slept, a network that changed) goes on where it was
  for 5 minutes, with its subtabs, unsaved edits and forms; it was 15 seconds. After that it is loaded anew, but edits of a
  script that are not saved are shown first, to copy (the browser asked whether to leave the page, again and again, and the
  page was dimmed for good). It connects at once when it is looked at, and asks the clusters nothing while it is away. On a
  phone that is signed in it also comes back by itself after slurp was quit and started again. The end of its web link
  still ends it at once, but such edits are shown to copy then too (they were gone), and in the notice that is over the
  page after a minute without slurp (its **Reload** lost them). The time a browser's shells are kept (Options: *Browser
  shells*) counts from the lost connection now, and 0 means 15 seconds. See
  [A page that was away](remote/web-ui.md#a-page-that-was-away).
- **The web UI**, for every browser:
    - A view opens at its top and comes back where it was left (a job was opened where the view before it was scrolled to).
    - A page that loses its connection while it is still loading says so, with **Reload** (it stayed white).
    - A script edited over a slow connection stays as you typed it: letters were lost or went to the wrong place while its
      lines were marked, and **Save** wrote it so. What you type into it, or into a field, as the connection goes is there
      when it is back (the last seconds were lost). Undo stops at the text of the file (once more, and the editor was empty).
      On a touch screen a tap into it counts also in the moment its findings are marked (now and then the caret stayed where
      it was, and what you typed next stood there).
    - What is selected in a file's text (up to 2000 lines) stays selected while you scroll and while lines come, and is
      copied whole, with its empty lines (they were missing). A click, and one with `Shift` further on, select all between them.
    - **Copy the screen** copies what is seen of a shell, also scrolled back (it copied the end of the output), and a line
      that is wider than the terminal as one line.
    - The transfer wizard's buttons stay in its window when the browser's is low. Quota's table scrolls in its own frame,
      not the whole window.
    - The click after a tab was dragged counts, and the chosen tab stays in view. The connection has one dot, in its
      colour.
    - The countdown to the next automatic reload says *off* once it is switched off, and that it waits (it stood at the last
      time it had counted to). **Reload** of a job whose tab is not connected says so (it did nothing).
    - A shell no longer stands still after the network changed, and has the size of its terminal then.
    - A page that is back after its connection went says what is so now (a transfer that was done could go on saying
      *RUNNING 28 %*).
    - A tab's login stays in sight while slurp logs in again with the command before the login (now and then it was gone
      for a second).
    - No empty strip is left under every view once a transfer's picture was drawn.
    - A second browser tab that is closed before it has loaded no longer costs the open page its place in slurp.
    - Nothing typed into a shell while slurp does not answer, and nothing tapped once the page is dimmed for it, is done
      when it answers again (a **Submit** given up meanwhile was; so was the second of two commands, where the first was
      lost).
    - On a tablet the notifications and *slurp not reachable* are over the on-screen keyboard (they were behind it).
    - A long path in a notification stays in its box (in Chrome, Edge and Safari its end was beyond the window's edge).
    - A list has all its rows also when they changed while the page was in the background (a locked phone, another tab in
      front), or came just as the list was opened. Now and then its last rows were missing, or all of them, until a row came
      or went, or you scrolled; and one that was scrolled went back to its top, its last rows out of reach.
    - A list fills its window also when that gets much higher (it had an empty part until you scrolled).
    - A log that is followed stays at its end when there is less room for it (a phone that is turned, its keyboard, a
      lower window) and after another subtab was shown for a moment. It stood still then, and its button still said
      **Stop following**. So it did when more than 1 MB was written while the phone was locked or another subtab was
      shown: its end is there then, with the numbers of its lines.
    - What you read in a file stays where it is when there is more room for a moment (the keyboard closed and opened again, a
      phone turned and back). Near the end it went out of sight, and a search then passed over up to four matches.
    - **Next** and **Previous** in a file bring a match into sight that stands far right in a long line, and it stays there when
      the phone is turned (on a phone it was out of sight from about column 40 on). They go on also when they are pressed
      again at once, right after **Top**, **Bottom** or **Go to**, over a slow connection too, or while the text still glides
      after a swipe (they went on from the place before until the page had said where it is), and look in a file that is not
      there yet once it is. As you scroll on from such a match, and on a phone wherever you had moved the text to the side,
      the lines are back where they start once they all end before what is in sight (there was nothing but their numbers).
    - A line or a word that takes long to find in a huge file no longer takes you away from where you have gone meanwhile
      (**Top**, **Bottom**). Nor does a part of it that you had scrolled to and that comes only then: you were 1 MB before the
      end, and a log that is followed was not followed any more. And scrolling reads on also where you came to the end of what
      is shown during a search that finds nothing (it did nothing there until you had gone up a bit), and up in a log that is
      written to each second when the way to slurp and back takes longer than that.
    - A log that is followed goes on while the rest of it is searched (it stood still until the search had ended, up to 10
      minutes for many GB). **Bottom** or **Top** ends the search, and **Next** or **Previous** pressed again does not begin it
      anew.
    - A match in a file, or the line you went to, stays in sight when a phone's keyboard comes (it was below the edge then,
      and Enter found one of those before it again).
    - A long line of Chinese, Japanese or Korean in a file can be scrolled to its end (half of it was out of reach). Where emoji
      stand in a line, what you search for after them is what is marked (it was one letter further left for each of them),
      and a click on a path after them opens it.
    - A click on a path in a log opens the file that it names, also while the lines before it are just being read (another
      one opened then, which another line names).
    - `End` goes to the end of a log that grows (one time in six it stopped before it, and the log was not followed).
    - A log with a progress bar of more than 4 MB (an hour of `tqdm`) shows its end, with the error after the bar. It came and
      went for as long as the log was open, and 1 MB was read each time. The bar is what it was at last (after more than 1 MB
      several of its states stood in its line, also in slurp's terminal).
    - Who has read up through more than 3 MB of a log that is followed keeps the place when lines come (it was up to 1 MB
      further down then).
    - A big log opens at its end also when another subtab is shown before it is there (it was somewhere in its middle), and a
      search that goes on in the file meanwhile shows what it found.
    - An HDF5 file that is opened at an item, by a link in another file, has its tree at that item, also on a phone (behind
      **Contents**) and where another subtab was shown meanwhile. The tree was at its top.
    - A guide that is opened at a heading, and the catalogue at a rule, is there also where another subtab was shown for
      longer before it had loaded (it was at its top).
    - The catalogue that was opened at a rule stays where you are when the cluster has said what it has (some seconds later
      it went back to that rule, from where you had scrolled or from another rule you had chosen).
    - The catalogue is at the rule it was opened at also over a slow connection (the first time it was at its top, or
      some lines off).
    - A heading that a guide, a Markdown file or the catalogue was opened at stays in sight when a phone is turned (in the last
      part of a long text it was gone in Safari, and in every browser if another subtab was shown meanwhile).
    - A search in the catalogue shows its matches from the first one on (typed further down, or in a catalogue that was opened
      at a rule, it showed the last ones).
    - **Reload** of an HDF5 file stays in that file when a link to another one is chosen in it (it opened the other one again).
    - An item of an HDF5 file that you choose while the file is loaded again is shown (the one before came back).
- **Web links**:
    - Two of them at the machine's name in the tailnet (two HTTPS ports, or one over HTTPS and one plain) no longer get in
      each other's way in one browser.
    - Two of them at the machine's name in the tailnet that are made at the same moment get a port each (both took 443, and
      the second did not open as long as the first was there).
    - Who reaches the port of a link without its token can no longer keep others out: a thousand connections that said
      nothing did, and filled `holder.log` with 8 MB a second. The web view has 400 at a time (100 on a Mac), and a silent
      stranger's goes first. Strangers leave nothing in the log any more, and it has an end: at 5 MB it becomes
      `holder.log.1`, in place of the one before. Nor can they fill the memory (80 connections with large requests took
      1.5 GB in 3 seconds).
    - On a Mac the `tailscale serve` of a link by the machine's name ends with slurp also when slurp was killed; it went
      on, to a port of the Mac that another program could take.
    - Where Tailscale's service does not run, slurp says how to start it (`sudo systemctl start tailscaled`); it said
      `sudo tailscale up`, which does not start it.
- In the terminal the `?` key opens the help of a dialog too, as its **?** does (it did nothing there; in a text field
  it is typed, as before), and that of **Old files in scratch** also from its field for the days. A click on the **?**
  leaves the keyboard to the field one types in.
- A backspace over é, ü or 한 takes the whole letter also where a program leaves the line to the terminal (`read`, `cat`,
  a passphrase), on the cluster too: in the shells and logins of slurp's terminal and of the web UI, in a shared shell, and
  in the editor of **Edit outside**. It took a part of the letter, and what was typed came out broken. (In a shell on a
  job's node it still does: Slurm makes that terminal.)
- In slurp's own terminal a wide letter (한, 漢, 😀) goes from the screen with the backspace that takes it; it stayed
  there, and **Copy the screen** could end slurp then. One for which a single column is left at the end of a line stands
  on the next line; it was not shown at all.
- In slurp's own terminal a line goes on behind ⚠️ or ❤️, behind a vowel sign in Thai or Hindi, and in Korean names of files
  from a Mac: the rest of it was missing.
- In slurp's own terminal a shell keeps its lines when the window gets lower: those that no longer fit are in the
  history, come back when it gets higher, and the prompt is in sight. They were gone, also with room below them, and
  what was typed was not shown before Enter. In a narrower window they keep their ends, which are there again when it is
  wider. Columns made with tabs stay in line in a window that got wider, the bar of `apt` stays at the bottom, so does
  what a script draws again and again in one place (`tput sc`, then `tput rc`), and what was there before a full-screen
  program is back also where one before it had never ended (a connection that broke while `less` ran). GNU `screen` and
  `tput init` no longer clear the lines that were there, and `tmux` no longer has `6c` typed at its prompt as it starts.
- In slurp's own terminal `tmux`, `nano` and `htop` show the right lines: where several moved at once the old ones
  stayed (a script pasted into `nano` was shown with other lines than those it saved, `clear` in `tmux` cleared
  nothing). In a shell that is not set to UTF-8 `watch` shows whole numbers (20000000 was 20), and a box has lines (they
  were the letters `l`, `q` and `x`).
- In slurp's own terminal two quick clicks on tabs, another one and back while slurp is busy, no longer end slurp and
  all its shells, nor does **New password** in the window of a link, nor a search for a word like `[/scratch/run1]` that
  the file does not have. A word in brackets (`[error]`, `[100%]`) is no longer missing in what slurp says. The window of a
  link scrolls to all of its commands: in a terminal of 40 lines the address to open, or the `ssh` command, was cut off
  below its edge. **Options** shows the **Forget** of what slurp remembers: it lay beyond the window's right edge. And after
  a start the buttons of the kept subtabs stand in their order (with several files they often stood in another one, such as
  1 3 5 2 4 6).
- **Several clusters** in slurp's terminal: what a view does goes to its own cluster, also once another tab is shown.
  **Save** in a script, and a click on another cluster's tab before it was written: the text went into the file of the
  same path on that cluster, without a question; so it could when the subtab was closed in the middle of a Save. The reason
  that one gives for a cancel was kept with the job of that number there. And while a tab with a script or a followed file
  open waits for its login, the other tabs go on (after a minute or two nothing loaded in any of them).
- **Categories**: a change of them (a new one, a job put into one, notes, the reason of a cancel, what a rule does as the
  job list loads) at a moment when the cluster gives no answer, or its home is on a disk that is down, says so and is not
  made. It could put a file with nothing but this change, or nothing at all, in the place of all categories, also of those
  of other clusters with the same home (in all versions before). A job list that is loaded in such a moment keeps the
  categories it had, and slurp says why (it had none then, and what one wrote as the notes of a job took the place of
  those it had). What was changed while the cluster could not be reached is written before a newer change (the next load
  wrote it over that). Two tabs whose clusters have one home keep both of two changes made at the same moment (one was
  lost). A category is not moved to where those in it would be more than 8 levels deep (they were gone with the next
  change, with their jobs and notes). And a cluster whose Slurm does not answer when a new tab asks for its name is asked
  again; it was taken for one named "default" from then on, without the categories it had.
- **Settings**: a `config.json` that cannot be read, as after a comma too many typed by hand, is kept beside the new one
  as `config.json.unreadable`, and slurp says so. The new one took its place as slurp started, so the tabs and all
  settings were gone (in 0.9.0 and 0.10.0; in 0.8.1 with the first change). While the disk of the home gives no answer
  no settings are written; they could take the place of the others. And a slurp that started without the tabs of the file,
  as it could not be read just then, leaves them in it once it can (it wrote its own over them).
- **Script view**: a script longer than 1 MB is no longer cut. Only its beginning is read, and **Save** and *Mute … in
  this script* wrote just that into the file (in the tab **Local**; over SSH they failed). It says now that it shows
  only the beginning, and **Edit** and **Fixed copy…** refuse; so for a script that is not all UTF-8 (Save wrote � for
  the rest) and one that could not be read (an empty editor). *Mute … in this script* works for the first two, writes a
  rule once, and where slurp reads it, also in a comment with words after its rules. Over SSH a text of any length is
  saved (from about 96 KB on it was "Argument list too long"), and so is the script of a job that is started again with
  the one Slurm kept, byte by byte (what is not UTF-8 in it became �, a form feed a line break).
- **Script view**: **Save** writes all of the text or, where the disk is full, a quota is reached or the connection
  ends, leaves the file as it was (it was empty then, or had the beginning), or says that it could not. It asks before
  it writes over a change of the file that slurp was just reading when **Edit** was pressed. In slurp's terminal
  **Edit** refuses a script with a form feed or another character of which its editor makes a line break: Save wrote it
  so, and the rest of a comment was a command. The check P08 (*the script file was changed after submission*) no longer
  says that of every script longer than 1 MB.
- **Script view** on a slow cluster: **Explain** before the checks are done leaves the text as it is in the file (it
  went back to the one before, and **Save** wrote that). **Save** pressed twice is not held for a change by something
  else, and it writes nothing while the cluster does not say whether something else has changed the file. What you type
  while **Reload** reads the file stays (it was gone). What you typed and took back does not come back: when a check of
  it ended after **Done**, it was shown as the file's text, and the next **Edit** and **Save** wrote it. **Done** asks
  also when all of the text was deleted (it showed an empty script), and not about what **Save** is just writing, nor
  does the ✕ of the subtab. What is asked once another tab is shown says of which tab the script is. **Submit** says when
  the checks are not done yet, also when you typed while they ran, or what they found so far (it said that they found
  nothing). In slurp's terminal a subtab that is closed while its script is checked no longer shows an error (*No nodes
  match …*).
- A file that is followed shows its end when it is loaded again, also one that was opened at its beginning (it went back
  there, and what was written then was not seen), and goes on by itself after it could not be read for a while, also when
  the connection went just as it was read, or the file was emptied just then (a job that starts again), or its size was
  ahead of what could be read (a network disk): it stood still then. A progress bar in it is one line: each second what
  was new of it was put after what was there, on one line that got longer and longer (and could not be scrolled to its end
  in the web UI). The code of a colour that a program writes in two parts is not left in it (`INFO[0m`). A line of it is no
  longer missing, and all lines after it numbered one too low, once you have gone up and down again after more than 1 MB came
  at once. One that is followed for hours is shown 4 MB at a time too when its program writes in blocks (what was shown grew
  without end, in the memory of slurp and of the browser). Who reads near its beginning in slurp's terminal stays there then
  (lines from far below stood there, without a key pressed). **Follow** goes to its end also when more than 1 MB was written
  since it was opened (in the web UI it stood still where the first MB of that ended, in slurp's terminal some way before the
  end until the next line came).
- **The file window in slurp's own terminal** goes where you lead it. `g`, `PageUp` or the wheel right after `G`, or
  right after a file was opened at its end, counts (the end was there again a moment later). With the wheel and the
  scroll bar you get away from the end of a log that is followed (the next line took you back), and through a file of
  more than 4 MB (the fourth megabyte was the last one). One `PageDown` at the end of what is shown brings the next page
  (it ran on to the end of the file). A log that is followed goes on while the rest of it is searched (it stood still
  until the search had ended), and `g`, `G` or a line you go to ends the search, or a *Go to* that is still being read
  (that took you away again once it was done). `f`, `G` and `g` count also while a big file is still opening (they were
  lost).
- A file that could not be read, as the cluster did not answer, is read again by **Top** and **Bottom** too (`g` and `G`
  in slurp's terminal; they did nothing, only **Reload** did). One that is opened just then, or a directory, is said to
  have no answer, and one in a folder that you may not enter, or on a disk that is down, why it cannot be looked at (all
  of these were said not to exist). A search in the rest of a big file that gets no answer, or whose file is gone, says
  that it failed (it said that the word was not found). And it finds a word also in a line with a character that is not
  UTF-8 (a ° that an older program writes), in a file with zero bytes before it, and where a colour begins or ends
  within it (a compiler's `error: …`): *not found* it said of these too.
- A file whose lines are 100 kB and longer (a matrix, JSON lines) stands still once more than 4 MB of it were shown: its parts
  were read again and again, about a megabyte each time, for as long as it was open, and the lines in sight changed by
  themselves.
- A form feed in a file (`^L`, with which a Fortran program begins a page) ends no line in slurp's terminal: the lines after
  it have their right numbers (one too high for each of them), and none is there twice, or missing, once you have gone down
  and up again in a big file.
- Diagnostics that fail say *not measured*, or keep what was measured before. Why Slurm gave none took its place, under
  *measured at …*, and where slurp itself failed they said *measuring …* for good. So did a Markdown file in the web UI
  that could be read but not drawn (*reading …*); it says now that it was not read, or keeps what it showed.
- **Transfers** that run on a cluster: a run of thousands of files starts (its list of files was too long for one
  command, "Argument list too long"), and what `rclone` logs in with (the keys of an S3 endpoint, the password of an SMB
  one, the password or token of a WebDAV one) is no longer in the login node's list of processes. It was there for a
  moment (in 0.9.0 and 0.10.0), in a form that anybody can turn back, in the command that wrote it into the run's
  folder: other users of that node could have read it, unless the cluster hides the processes of others. Whoever ran
  such a transfer on a cluster with other users should take new keys, or a new password. The file that it was written
  into is removed from that folder in any case now, once the cluster's tab is connected again (it stayed when a run could
  not be started or its connection was lost, also after **Delete**). slurp does not know of one that 0.9.0 or 0.10.0
  left: look on the login node for `~/.cache/slurp/transfers/*/keys` (below `$XDG_CACHE_HOME` if that is set there), and
  delete it once no job of that transfer waits any more. `rsync` begins at once also with 10,000 files, named or the
  matches of a pattern (after half a minute or more).
- **Over a slow connection** a long answer (a file that the web UI downloads, a very long job list) is waited for as
  long as it comes. After a minute slurp took the connection for dead, in the middle of it and each time again, and
  every shell of that cluster ended with it. What a command has printed that was stopped at its time limit is not sent
  (the whole tab waited for it).
- **Where the login node's `/tmp` is almost full** (or `$TMPDIR`, or a quota there), a file that is shown or downloaded
  is the one on the cluster, or slurp says *no room left*. An answer for which there was no room twice was cut short,
  and what other commands printed came in the place of its end, without a word; once the disk was full there was no
  answer at all.
- **A search in the subdirectories** of a directory on a cluster no longer ends the connection when it is stopped (with
  Esc, or by the next search as one types on): half of the time it did, and every shell of that cluster ended with it.
- **A connection that ends** while slurp has a command run on the login node leaves nothing there once that command has
  ended. A shell of slurp's went on for good then, looking 100 times a second for a folder that was gone (in all
  versions before). On the login node `ps -u $USER -o pid,ppid,etime,args | grep '/bin/sh$'` shows those that are left:
  the ones with the parent 1 (the second number) and nothing but `/bin/sh` at the end; `kill` with the first number ends
  them. While a connection lasts, a command that has ended is gone also where the login node's `sh` is dash (Debian,
  Ubuntu): each stayed there as a process, some 5,500 a day in a tab that does nothing, and once they were as many as a
  user may have the connection ended.
- The tab **Local** has its job list also when a job runs in a folder whose name is not UTF-8: one such job, and nothing
  was loaded (over SSH it was).
- **Edit outside** with vim 9.1 shows all of vim's first screen; the end of it was missing (the lines after the text, the
  line at the bottom, the cursor's place). slurp opened again while vim runs shows the first line of the text, not what vim
  asks the terminal (`+q436f+q6b75…`).
- **Long job lists** (thousands of jobs, big arrays) load much faster and ask far less of Slurm:
    - The batch scripts are no longer loaded with the list (one `scontrol` for each queued job). Those of your own jobs
      are fetched when their row is in sight, once per array, and kept. Until then a queued job shows its `sbatch` line
      and has no findings about its script; other users' jobs stay like that. See
      [The job list](guide/job-list.md).
    - The pending tasks of an array come from `squeue` in one line, and `sacct` is asked again only for the jobs its first
      answer leaves out. Pending tasks now have their accounting too (their `sbatch` line, their log's path).
    - The checks of the list take seconds instead of hours for very long lists, and a new load stops those of the load
      before. The pending tasks of an array that differ only in their id are checked once: a path with the task's id in
      it is looked up, and what is found there said, for the first of them only (the job window checks its own task).
    - Over SSH, big answers are read much faster, at most 20 commands of one request run at a time, and one that does not
      answer in time no longer costs the others their results (error files were shown as missing, progress was gone).
- The check G05 (each run in its own directory) no longer takes `> out_$SLURM_ARRAY_TASK_ID.txt` for a fixed file name.

## 0.10.0 (beta), 2026-12-18

- **The web UI**: This slurp in your browser (`W`) and its web links open slurp as a web page, beside the terminal:
  both work at the same time, and so do several browsers, each with its own view (no lock screen). It has the tabs
  with their connections (Connect, the tab's login typed in the browser), the job list as the terminal's (each
  browser with its own sort, filter, only problems, marks and opened arrays), a job in a subtab of the browser's (its
  details, checks with the checked script, diagnostics with the memory over time, progress, files and steps, Run on
  the nodes; Cancel job with its why, Restart, Run array, Notes, Categorize), an array's view (cancel all of it or
  its pending tasks), and the browser's own shells, on the tab or on a job's node: they stay a while after their page
  goes (Options: *Browser shells*, 5 minutes) and come back with a reload of the same browser tab. What the job list,
  the job window, the array window, the file windows and the categories window reach by a key is a button there; the
  guides and the rest follow. See [The web UI](remote/web-ui.md). The terminal page (slurp's terminal in
  the browser, with Take over) is at `/terminal`. It needs `nicegui`, now in the `web` and `all` extras; without it the
  web links open the terminal page, as before.
- **The web UI**'s files: a directory in a subtab, as the terminal's directory window (the places, Shell here, the
  listing with permissions and what you cannot do, sorting, hidden files, Follow, the search in the subdirectories, a
  directory entered in place with Back), **Open a directory…**, the file picker for a job's **Progress file…**, and
  **Download** of a file to the browser's computer: streamed from the cluster, of any size, nothing of it kept on the
  machine slurp runs on. A file opens in its view, as in the terminal: the pager (a large file read in parts as you
  scroll, its line numbers, Top, Bottom, Go to, Search in the rest of the file, Follow, Reload; a command's output with
  Run again and Watch; a path in it opens on a click), a Markdown file rendered with its contents, a job script in the
  script view (its findings, Explain, Edit checked as you type, Save, Test, Submit, Fixed copy), a core dump in the core
  view (what it is from, GDB in a browser shell). A job's files, sacct's fields, its steps, What changed and the output
  of Run on the nodes open there too, and the paths in its notes are links.
- **The web UI**'s transfers: a **Transfers** tab, always first in the header, with the list of transfers as the
  terminal's (a click chooses a row, the bar above acts on it: Pause, Continue, Run now, Edit…, Delete; each browser
  with its own sort), a transfer in a subtab (its state, the cards of its endpoints with their paths as links, the
  picture of how its data flows, its buttons, its progress and rate, its runs and one run, its check, its log), **New
  transfer** and **Edit…** in the wizard with its five steps and the path picker (a folder of either end, listed with
  that end's connection), your login of a direct route in a terminal in the browser, and **Endpoints** (the list, an
  endpoint's window, New endpoint… and Edit… for S3, SMB, WebDAV and Globus, a tab's Globus link, the Globus login
  with its page opened in a new browser tab). What a transfer says on its own (done, failed, paused) shows in every
  browser. A secret typed in a form goes to slurp and the keyring of the machine slurp runs on, and is never sent
  back to a browser; a page that came through a Cloudflare link says that Cloudflare carries what is typed.
- **The web UI**'s links: the header says what the terminal's footer says of the shown tab's links and its drive (a
  click: the list of links and sessions, as the connection window's, with the tab's drive) and counts down to the web
  link that ends first (⏱), with the terminal's warning five minutes before in the pages that came through it.
  **From your own terminal…** where a shell opens, **Map a directory…** beside Shell on the cluster and **This slurp
  in your browser…** in the header open the setup of a link (the relays with what each means, logins, expiry, a
  password or a key, Cloudflare for a web link); then the link's window: its state, the commands with **Copy**, the
  slurp helper (**Open on my computer** by the browser itself, **Set up the helper…** with the setup as a download),
  **New password**, **Extend lifetime…**, **Revoke**. A link's password and the token of a web link's URL are dots in
  the page and never text in it: only **Copy** (to the browser's clipboard) and **Open on my computer** (the helper's link, for
  the slurp helper) send the real one to the browser that clicked; a page that came through a Cloudflare link says
  that Cloudflare carries what they send. In the list, **Open** and **Disconnect** act
  on the row chosen, the link a page came through is marked (**◀ this page**; revoking it or disconnecting a session
  of it warns that this may end this page), and a tab's drive is mounted, unmounted and remounted **on the machine
  slurp runs on**, said so in its titles. A browser may make, extend and revoke links as the terminal, web links
  included. See [The web UI: Links](remote/web-ui.md#links).
- **The web UI**'s tabs and connections: **+** after the header's tabs and a **✕** in each, as the terminal's. + opens
  the form of an SSH connection (Name, SSH destination with the Hosts of `~/.ssh/config`, **From a site** with its
  chooser, the full settings, **Run before login**, the marks and *Add anyway*, **Browse…** for a key on the machine
  slurp runs on with names only, **Test** with the check in a terminal of the page); the tab added is shown in that
  browser with its login, while the terminal and the other browsers keep their tab. ✕ asks the terminal's question
  with who else shows the tab, and is refused while a script of the tab has unsaved changes in the terminal; a page
  whose tab is closed goes back to the tab it showed before, and the dialogs it had open of that tab go with it. A
  click on the header's words of the connection (or on a tab's name in the Endpoints) opens the tab's **connection
  window**: its rows as the terminal's, kept current, **SSH settings…** (the same form, with what applies on the
  machine slurp runs on, **Save**), **Links…**, **Check…**, **Reconnect** (the login in that browser) and
  **Disconnect**. New endpoint… → SSH and a tab's Edit… in the Endpoints open the form too. What a browser does to a
  tab is told as below. See [The web UI: Tabs and connecting](remote/web-ui.md#tabs-and-connecting).
- **Tabs and the web UI**: what a browser does to a tab is said in the terminal, with who did it (the web link its
  page came through): a tab added, a tab closed, a tab's SSH settings saved (a changed *Run before login*,
  ProxyCommand or ssh option is in the notice), Reconnect and Disconnect of a tab. A tab added, closed or its settings
  saved is also written to slurp's log and the log of links, with who did it. What the terminal does to a tab is said
  to the browsers the same way. A tab's **SSH settings…** are no longer saved over what another view saved while the
  form was open: Save says that they were changed meanwhile, and the form stays. The connection window of a cluster's
  tab that has no session yet (one opened from the Endpoints before it was ever shown) says *not connected* in its
  title; it said *local*. A tab closed from a browser closes the terminal's windows of it (its connection window with
  a check over it, its SSH settings, its drive), and what such a window would still do to the closed tab does nothing
  (Reconnect, Disconnect, Mount): its Reconnect logged in again for a tab no view had.
- **The web UI**'s ☰ menu, categories and Options: **☰ Menu**, first in the header as the terminal's, with what the
  web UI has of it: **Categories** and **Options**. Categories opens the categories window of the tab shown in a
  subtab of the browser's, a job's category opens it at that category in a subtab of its own: the tree with its
  counts, a category's numbers, notes with their links and jobs (asked of Slurm only while the subtab is shown), a
  click chooses a row and its id opens the job; New, Rename, Delete, Hide, Notes…, In the job list (this browser's
  job list filtered to it), Categorize… and Take job out (the marked jobs, else the one chosen), Reload with the
  terminal's questions; **Rules…** with what each rule matches now, New…, Edit…, On / off, Delete and Apply now…, the
  form with what its pattern matches as you type. A change goes to the categories as they are then: one of a
  category or a rule another view took away meanwhile is said, not made, and every view follows at once. Options
  changes slurp's work from a browser (what a tab starts on, the shells' scrollback, the browser shells' minutes, the
  progress settings, the relay, the muted rules with a filter, Forget of what slurp remembers); the terminal's look
  (its themes, icons, the Copy settings) is shown as the terminal's, set in slurp's terminal. Save writes only what
  was changed in that dialog; what slurp refuses is said in it. A dialog open in another browser takes what was
  saved in the fields it did not change and says so; the open job and script views check again when the muted rules
  changed. See [The web UI: Categories](remote/web-ui.md#categories) and [Options](remote/web-ui.md#options).
- **Categories**: the categories window's Reload in the terminal (the file read again: another slurp may have changed
  it) is followed by the job list, the job windows and the browsers of the tab; only the window itself showed it, a
  browser kept a category another slurp had deleted until it reloaded it too.
- **Options and the web UI**: what a browser saves of Options, or a rule it mutes with *Mute … everywhere*, is said in
  the terminal with who did it (*options saved from a browser (through web link …): Browser shells …*, *rule R07
  muted from a browser …*), and the terminal's windows check their jobs again when the muted rules changed, as after
  its own Save. The terminal's Options, open meanwhile, follows: the fields not changed in it show the new values,
  those changed in it keep theirs, and it says so (*Changed meanwhile: … What you did not change here shows the new
  values; Save writes only what you changed.*), and its list of what slurp remembers shows what a browser's Forget
  left. What the terminal saves or mutes is said to the browsers the same way.
- **The web UI**'s job wizard: **New job script** and **Interactive job** in the ☰ menu (as the terminal's menu
  orders them), and **New job script…** above the job list, each the terminal's dialog for the tab shown. New job
  script: the kind of job, the cluster's accounts and partitions (with their numbers), the fields a kind and a
  partition fill in, the file following the job's name, the script as it will be written; **Create** writes it with
  `logs/` next to it and opens it in the browser's script view (Test, Submit…); a file that exists or a write that
  fails is said in the dialog, which stays. On a local tab it says that it writes on the machine slurp runs on.
  Interactive job: the account (typed, completed or picked), the partitions `sinfo` lists, the time, nodes, GPUs and
  name write the editable `sbatch` command; **Submit** runs it once, in the login directory, says its answer in that
  browser and loads the tab's job list again; on a local tab it says that it runs on the machine slurp runs on. What they ask of the cluster runs with the connection of the tab the
  browser shows. See [The web UI: New job script](remote/web-ui.md#new-job-script) and
  [Interactive job](remote/web-ui.md#interactive-job).
- **The web UI** has the rest of the terminal's windows: a tab's **overview** as its first subtab (what the cluster
  is, its health, the SSH session, Jobs with its counts, Quota, Health, Connect, Disconnect or Abort, SSH settings…,
  the site's links, Reload; asked while shown), and a tab starts on it or on its job list as Options' *At the start a
  tab shows* says (saved without effect in a browser until now); **Jobs** has a ✕ as in the terminal, the overview and
  the ☰ menu open it again. **Health** and **Quota** as dialogs (Health's border coloured by its level, Quota's bars by
  how full; its command stopped on the cluster when the dialog closes); **Old files in scratch** in a subtab, the tab's
  one search shared with the terminal and every browser (Abort stops it for all, said with who; Touch with the
  terminal's question, logged and said with who); an **HDF5 file** in its view (the tree, an item, a dataset in pages
  of 200 rows × 50 columns with Rows ↑ ↓ and Cols ← →, the selection, a `*.md` string rendered, an external link in a
  subtab of its own, Reload; read in slurp's process, the file closed with its subtab or page; `h5dump -H` without
  h5py); the **guides** and the **rule catalogue** in subtabs of a tab, with its cluster's numbers, their links between
  them (a job's findings, Placement's NUMA guide and a kept reason's *dependencies in the guides* open them); a **?**
  in every view and dialog with its help in the browser's words; **About slurp** (? slurp in the header) with Copy
  details; **Check for updates**, **⬆ slurp <version>** in the header with the terminal's dialog and Skip this
  version. The ☰ menu has these entries in the terminal's order, and no Quit: slurp is quit in its terminal (its Shell
  on the cluster, Open a directory…, Map a directory… and This slurp in your browser are buttons beside the subtabs
  and in the header, Transfer data and Endpoints on the Transfers tab, as before). See
  [The web UI](remote/web-ui.md#the-overview-and-jobs).
- **The job window** and the web UI's job view cancel a single step: **Cancel** in the row of a step that runs (in the
  terminal also `x`), after asking; the job goes on with the rest of its script.
- **Old files in scratch**: Abort stops the search on the cluster: the `find` over the scratch directory and the rest
  of its pipe ended there (they ran on until the find was through, and on a local tab Abort waited for that). The
  search of a tab is one, shared by every view that shows it (the terminal's subtab, a browser's): a second view shows
  the search that runs or ran instead of starting another; Abort stops it for all of them, said with who did it; it
  stops when no view shows it any more. A touch is written to the log with who did it and said in every view.
- **Old files in scratch**: the window opened while the tab's search runs or ran (in a browser) shows it at once, its
  directory, *Abort* and its files; it showed *Search*, no directory and no files until the search changed. A touch
  that failed no longer leaves *touching …* in the window: it lists its files again.
- **The overview and Health** of a tab ask the cluster once for both (and for a browser's): Health's Reload joins a
  load the overview started, and its answer is the overview's (each asked on its own before).
- **Options**: Save writes only what was changed in that dialog. It wrote every setting it showed, as it was when it
  opened: what was saved meanwhile elsewhere (a rule muted with *Mute … everywhere*, a drive remembered, a theme
  chosen, another view's Options) was put back. The muted rules are written as the ones added and taken out in the
  dialog, a forgotten drive is taken out of the drives as they are then. A muted rule this slurp does not have (a
  newer slurp's, one written by hand) stays: Save took it out, and said *Muted rules* saved when another field was.
  *Mute … everywhere*, a drive's mount and a progress file or pattern chosen no longer put back what a browser
  saved, muted or forgot at the same moment.
- New job script, also in a browser: a file typed without a full path (`sim.sh`, `run/sim.sh`, `~/run/sim.sh`) is in
  the tab's home, where the script runs. On a local tab it was written in the directory slurp was started in, with
  `logs/` there, while the script's `--chdir` was the home, which had no `logs/`; on a cluster tab `--chdir` was the
  relative directory, and `~` was not the home.
- New job script, also in a browser: Create in a tab whose session ended meanwhile says so as a write that failed
  (*…/myjob.sh: the session ended*; a browser in the dialog, which stays). It said *create failed: …* as an error of
  slurp's, logged with its traceback, and a browser's dialog said nothing.
- New job script, also in a browser: Create says when `logs/` cannot be made next to the script (*…/logs: mkdir: …*,
  as a write that failed; the dialog stays, the script is not left behind). The script was written and opened without
  it, and its job's output had nowhere to go.
- New job script closed before the cluster's numbers came no longer says *load_facts failed: No nodes match …* as an
  error of slurp's.
- New SSH connection and a tab's SSH settings: a destination, host, user or jump host that starts with `-` is refused
  by Add, Save and Test (*the SSH destination starts with -: '…' (ssh would read it as an option)*). ssh read it as an
  option of its own: with an older OpenSSH, a destination `-oProxyCommand=…` ran its command on the machine slurp runs
  on, and the notice of a tab added from a browser did not show it as a command.
- New SSH connection, **From a site**: a user filled in before the site is chosen is followed by the site's jump
  host and its command before the login when it is changed afterwards (they kept the first user: *bob@ela.cscs.ch*
  stayed when the user became *alice*).
- Links with the web UI: a link made, extended, revoked or given a new password in a browser is said in the terminal
  (*link … made from a browser (through web link …)*) and written to the log of links with who did it; what is done
  in the terminal is said to the browsers. What a web link says (a login, its relay lost) goes to every browser,
  whatever tab it shows. The connection window's table of links says how many pages of the web UI are open through a
  web link (*2 pages of the web UI open*).
- Wording: the machine slurp runs on is called that (*the machine slurp runs on*) in every text of the terminal, the
  web UI, the help and the guides, and no longer *this machine* or *here*, which in a browser on another computer
  reads as the browser's: the texts of links, drives, transfers and endpoints (the direct relay, Cloudflare's note and
  the question before cloudflared is downloaded, *Map a directory*, the connection window's **Drive on the machine
  slurp runs on**, what sshfs, FUSE, rclone or a keyring is missing where, the notes on the keyring, a route's note
  and the line under a transfer's picture: *· not through the machine slurp runs on*, New endpoint's note: *The
  machine slurp runs on and the cluster tabs are endpoints already*), *No Slurm on the machine slurp runs on*, a local
  shell's name (*shell on the machine slurp runs on*, *shell in … on the machine slurp runs on*), the form of an SSH
  connection and what a site needs (*cscs-key is not installed on the machine slurp runs on*, *~/.ssh/key does not
  exist on the machine slurp runs on*), the categories kept while the cluster cannot be reached (*the change is kept
  on the machine slurp runs on and written to the cluster with the next load*), the site packs' steps, and About
  (**The machine slurp runs on**). Where there is little room it is *slurp's machine*: an endpoint's kind and place
  (*Local  (slurp's machine)*), a route's name (*on slurp's machine*, *rclone on slurp's machine*; in the list of
  transfers *rclone · on slurp's machine · in slurp*, which said *rclone · here · in slurp*), the boxes of a
  transfer's picture (*on slurp's machine: the data passes it*), where an rclone transfer runs (*on slurp's machine
  (stops when slurp quits; …)*), the placeholders of the SSH form and the choice of Options → Copying. *Your machine*,
  *your computer* and *this computer* stay where the reader's own is meant (a link's commands, the slurp helper, a
  page's Download).
- Map a directory, on the machine slurp runs on: a directory of the cluster with a comma in its name is mounted as it
  is. What followed the comma was read by sshfs as an option of its own (*,ssh_command=…* names a program that it
  then runs on the machine slurp runs on: the directory can be typed in a browser now). A tab whose destination
  starts with a dash is refused (*cannot mount …: sshfs would take it for an option*).
- A web link's window: the tunnel's note says that ssh asks for the password *(above)*; it said *(below)*, and the
  password is above the commands.
- Transfers, in the terminal too: the automatic reload is shared by the views of the transfers (a view's reload
  counts for the others: every endpoint was tested once per view), and the countdown counts from the last reload by
  any of them.
- Transfers: the keyring is no longer asked each second for the endpoints' list, an endpoint's window, the wizard and
  a transfer's details (a locked keyring could hold the terminal): what it has is read once and again when slurp
  writes to it, on Reload, Connect, Test, and when the wizard or an endpoint's window opens. A keyring that refused a
  read is asked again after a few seconds (it counted as empty until a Reload).
- Saving an endpoint checks first (its name, the keyring) and writes its keys after; a key the keyring refuses puts
  those written before it back (a save that failed half way left keys without an endpoint, or new keys with the old
  settings).
- Saving an endpoint while the keyring cannot be read (locked) is refused, *the keyring cannot be read: …*, and
  writes nothing: what it has could not be put back (a save that then failed half way deleted a key that was there).
- An endpoint's window asks rclone for its version in the background (the terminal held for as long as rclone took).
- Verify of a transfer is shared by its views: one that runs is shown, and not started a second time, whichever view
  started it.
- While a Verify of a transfer goes on, no run of it starts and it is not changed or deleted: **Run now**, Continue
  and Delete say *wait for its Verify to end*, Edit… and Save that *a transfer that is being verified cannot be
  changed* (a run started under a Verify, which then compared two sides that were changing).
- Connect on the card of a transfer whose endpoint was deleted says *this endpoint was deleted* (it said
  *(deleted): endpoints of the kind ? are not there yet*).
- A pause that does not work leaves the run as it was (a running one stayed *pausing …*).
- A transfer with rclone on the cluster whose tab is the destination names its cluster (If slurp closes said *It
  runs on ,*, Pause of its job *on ?*, Its job *its tab is not open*).
- Save in the wizard of a transfer that runs by now, is being checked, or was deleted meanwhile is refused and said
  (it was written over the running one, or put one back that was gone); **Edit…** then brings the wizard back as it
  was left, once (each transfer its own; with the result of a check of the transfer that ended meanwhile, not the
  older one the wizard had). A transfer that is being checked is not deleted or changed meanwhile (a check started by Run now
  outlived a Delete and ran a transfer that was gone).
- Delete of a transfer that cannot be deleted by now (it runs, or is being checked: started elsewhere after the
  question) leaves its subtab open (it closed, and the transfer was still there).
- The wizard: a speed limit of `nan` or `inf` is no number. A transfer job is not submitted with a line break or a
  control character in its partition, account or time limit (what followed it became a line of the batch script).
- After the Globus login for an endpoint whose login had expired, or lacked a consent, the endpoint is tested (the
  login's window came back at each Connect, until a Reload).
- Edit… of a transfer whose tab is closed keeps how the transfer names that tab (Save dropped its SSH settings and
  the command before its login: **Open its tab** then opened a tab without them).
- The guide and the help said that the wizard does not go on after a transfer job's test or its check from a node
  was refused: it says so and goes on, and **Run now** checks again.
- Notifications nobody caused (connected to …, a web link's logins and losses, too many keys, B09, the rules of the
  categories, changes to them written later, a drive's own events, slurp's warnings) also go to the browsers showing
  their tab; `connected to …`, a session that broke and one that stopped answering are titled with their own tab (they
  were titled with the one shown).
- The job window shows at once what another window or a browser changed of the job: its notes, category, why it was
  cancelled, and the interval of the memory watch (they showed with its next reload).
- Run array: a huge range typed in its fields is checked at once (each keystroke went over every id of the range).
- A tab that is not shown, loaded when it connected, lists the jobs finished within its own *finished since* (it took
  the shown tab's).
- The array window: why its tasks were cancelled is kept also when it is closed before Slurm answered.
- Categories: two changes at once (two windows, the terminal and a browser) no longer lose one.
- Categories: Notes… and Hide of a category, and On / off of a rule, that another view or slurp deleted meanwhile
  say so (*writing notes failed: the category … is not there any more (deleted meanwhile?)*) instead of making it
  again, with only its notes, hidden, or the rule alone.
- Rules of the categories: a rule changed in its form keeps when it was made, and Save of a rule left as it was writes
  nothing. A rule of an older file (one without the time it was made) got the time of the edit as when it was made,
  so it was written to the cluster even when nothing was changed.
- A job's check is shared by its windows (the terminal's and the browsers'): the latest one shows when the job is
  opened again.
- Web links: each has a token of its own, and once it ended (revoked, its time limit) its URL opens nothing any more,
  also when someone reaches this machine's port another way (another user of a login node, an `ssh -L` of one's own):
  before, one token opened slurp for all web links, and an ended link only lost its tunnel. Its open pages say that
  the session ended; it cannot be extended after its end any more (make a new one).
- The web view takes requests only for this slurp's addresses (localhost, IP addresses, its Cloudflare links'): a
  page whose name was pointed at 127.0.0.1 (DNS rebinding) does not reach a web link's tunnel in your browser.
- Quit also counts the browser tabs of the web UI.
- A request for the terminal page's socket that is not a websocket, or asks for a size that is not one (or larger than
  any screen), no longer leaves its ticket open for downloads. A font size in its URL that is not a number gives the
  usual size (it gave an error page).
- The terminal page's font (Roboto Mono) comes with slurp: the page asks no one else for it (it came from Google:
  every browser that opened the page asked Google, and offline the page had none).
- `slurp` attaches to the running slurp also after your last logout: systemd removes `$XDG_RUNTIME_DIR`, where it
  listens, and the running slurp now makes its socket there again within seconds, at once when a new `slurp` asks for
  it (on Linux: also `ssh -t host slurp` right after the login). A new `slurp` found none and started a second one.
  Another slurp that took its place meanwhile keeps it.
- The log file (`--log FILE`) is only for you (0600), also one an earlier run made: it was readable by every user of a
  shared login node (hostnames, commands, paths, job ids). If it cannot be made so (a file of another user), slurp
  says so. So are its other logs (`holder.log`, `holder.err`, `links.log`) and their directory `~/.local/state/slurp`
  (0700; the folders above it that slurp makes too).
- Diagnostics and the memory watch: GPU memory is that of all GPUs of the job's nodes, as `nvidia-smi` shows each GPU,
  plotted and said first; the job's own processes follow only where any of their memory was found. The plot stayed at
  0 while the GPUs were in use where the job's processes are not known (ParaStation's psslurm, as on JURECA) or not
  read (AMD nodes). Measurements already recorded show the nodes' GPUs too.
- Query current memory on AMD nodes reads the job's processes from `rocm-smi --showpids`' table: its `--csv` leaves
  them out, so the job's processes counted 0.
- Where Slurm lists no processes of a job (`scontrol listpids` empty, as with psslurm), its processes are those with
  its `SLURM_JOB_ID` in their environment: the job window's CPU memory (it said *unavailable*) and the busiest
  processes of the diagnostics are there again.

## 0.9.0 (beta), 2026-11-24

- Transfers, Browse…: a path typed while the start folder was still being
  listed is no longer replaced by that folder when its listing comes later.
- Progress of a job: no more "progress failed" now and then, when the latest
  `n/N` line of the output is alike in structure to the ones before but not
  the same (a word more).
- Job list: an array is one row from two tasks in the list on (was ten),
  e.g. the pending tasks `5439288_[9-33:8]` (four tasks); one task alone
  keeps its own row.
- Site packs for some 30 more sites, from each site's documentation:
  HLRS Hunter and Vulcan (PBS), the NHR centres (GWDG Emmy and Grete, ZIB
  Lise, KIT HoreKa, Paderborn Noctua 2 and Otus, TU Dresden, FAU Fritz,
  Alex and Helma, RWTH CLAIX); IDRIS Jean Zay, CINES Adastra, TGCC Irene
  (checks only: its login hosts are not public), CSC Roihu, PDC Dardel,
  Sigma2 Betzy, Saga and Olivia, Isambard-AI and Isambard 3 (`clifton
  auth`), EPCC Cirrus, Cambridge CSD3; TACC Vista and Lonestar6, PSC
  Bridges-2, SDSC Expanse, Purdue Anvil, NCAR Derecho (PBS); ALCF Aurora and
  Polaris (PBS), RIKEN Fugaku (Fujitsu TCS), ABCI 3.0 (PBS), TSUBAME4.0
  (Grid Engine), Pawsey Setonix, NCI Gadi (PBS). Those without Slurm say
  so in **From a site**.
- Site packs say their site's batch system (`scheduler`: slurm, pbs, tcs,
  sge, lsf, flux, other). A cluster without Slurm says so in the search of
  **From a site** and in the form: slurp logs in there and has its files,
  shells and transfers, but no job list and no checks of job scripts.
- The categories subtab is called **Categories**, capitalised as the
  other tabs (also in its breadcrumbs).
- New SSH connection from a site that logs in with a key only (CSCS, JSC,
  LUMI, Karolina, MeluXina, Vega, Discoverer, Deucalion, Snellius): the
  identity files have a yellow border while empty, as the user has; Add or
  Test without one turns it red, with which key to fill in (Browse… finds
  it). Sites with a certificate, a password or a one-time code do not ask
  for one.
- More site packs, from each site's documentation: JSC JUPITER; the EuroHPC
  systems MareNostrum 5 (BSC), Karolina (IT4I), MeluXina, Vega, Discoverer
  and Deucalion; LRZ SuperMUC-NG, DKRZ Levante, MPCDF Raven and Viper
  (through `gate1.mpcdf.mpg.de`) and SURF Snellius; NERSC Perlmutter
  (`sshproxy -u {user}` for a 24-hour key, when a login without it fails),
  OLCF Frontier, TACC Stampede3 and NCSA Delta. Their clusters are in
  **From a site**; the checks know their scratch purge, parallel
  filesystems, GPUs, transfer hosts and login node limits where the docs
  say them.
- Site packs: the command before the login (`pre_login`) can name the user
  (`sshproxy.sh -u {user}`): the form fills in the user you type, quoted,
  and follows it (not when you changed the command yourself).
- New SSH connection, **From a site**: **Choose…** opens a window to search
  the clusters of all site packs (every word must match the cluster, its
  site, its host or the pack; `↑` `↓` while typing, `Enter` takes it), with
  how the highlighted one logs in below the list; **Clear** takes the
  choice back. It was a drop-down, long with many packs.
- Site packs for LUMI (CSC; `lumi.csc.fi` with a key of your own registered
  in MyAccessID or MyCSC; Lustre everywhere, container wrapper advice for
  Conda and pip) and CINECA's Leonardo (`login.leonardo.cineca.it`; 2FA with
  a certificate from smallstep's `step ssh login --provisioner cineca-hpc`,
  run in the login pane when a login without it fails; scratch purged after
  40 days; the data movers and the serial partition for transfers; A100,
  sm_80). Both are in **From a site** of a new SSH connection. Taken from
  the sites' documentation (docs.lumi-supercomputer.eu, docs.hpc.cineca.it).
- Checks, B14 (srun in a loop): `for`,
  `while`, `until` and `done` count only where a command starts, not in a
  comment (`# threads for the solver`), a string (`echo "wait for it"`) or
  as an argument (`echo done`). Before, such a word made every line after
  it "inside a loop". A loop that starts in the middle of a line
  (`cd x; for …; do srun …; done`) now counts too.
- Script window: the script is shown as soon as it is read (Reload too),
  its findings as soon as the script and its paths are checked; the quota
  where it writes and its environment follow. Before, nothing was shown
  until all of it was done, so a slow step (e.g. `lfs quota` hanging)
  kept it at "checking …" for minutes. The step that runs is said
  ("checking the script: its paths and programs on the cluster (12) …").
- New check P10: an argument of a program the job runs that looks like a
  path (`srun ./binary --flag a/b/c`, `--in=input.dat`, a python script's
  arguments, `mpirun ./app $SCRATCH/in.h5`) but is not there where that
  line runs (`--chdir`, the script's `cd`, `srun --chdir`). An output
  option's path (`-o`, `--output`, `--save…`, `--log…`, `--prefix`, …) only
  needs its directory. Not checked: paths an earlier line made or named
  (`mkdir`, a step that writes them, `cp … dir/`), options, URLs,
  `host:path`, globs, fractions, `/tmp` and `/dev` (other on the nodes),
  shell commands such as `cp` or `rm`. Scripts and jobs that wait only:
  a job that ran may have removed its inputs since.
- Checks of paths and programs (P02, P03 and the others): a relative path is
  checked where its line runs: after the script's `cd` or `pushd`, and for
  `srun --chdir`/`-D` and `mpirun -wdir` from that directory. Before, it was
  checked from `--chdir` (or where sbatch runs) whatever the script did, so
  `cd /run && srun ./sim` said `./sim` did not exist when it did. After a
  `cd` to a place slurp cannot know (`cd -`, `popd`, an unknown variable),
  relative paths are not checked until the next known `cd`.
- The file window (choosing a job's progress file, Browse… for an identity
  file) has **Reload** (`r`): the directory shown is listed again (also with
  a directory highlighted: not that one), the cursor stays on its entry.
- Job list: the countdown of the automatic refresh no longer stays at
  **⟳ 0:00** when the refresh is due but cannot start; it says why
  (**⟳ connecting**, **⟳ loading**, **⟳ not loaded**) and counts down again
  after the next load.
- SSH connections, identity files: a file that is not on this machine, a
  directory, or the `.pub` half instead of the private key is marked red at
  once, with what is wrong below it. Add and Test say so first and become
  Add anyway and Test anyway (red): pressed again, they go on (the command
  before the login may make the key).
  **Browse…** next to the field chooses a key on this machine (from `~/.ssh`;
  its content is not read or shown). The file window can now list this
  machine and leave out its preview.
- A new SSH connection **from a site**: the form lists the clusters slurp knows
  how to log in to (CSCS Alps: Daint, Santis, Clariden, Eiger; JSC: JURECA,
  JUWELS Cluster and Booster, JUSUF, JEDI). One fills in the form (the name, the
  host, at CSCS the jump host `ela.cscs.ch`, the key `~/.ssh/cscs-key` and
  `cscs-key sign --headless` before the login when a login without it fails);
  you fill in your user. The form says how the site logs in, whether what it
  needs is installed here, and what to do once (make a key; at JSC upload it in
  JuDoor). All of it stays to see and change before Add.
  The fields the site needs from you (your user) have a yellow border until
  filled in; Add or Test without them turns them red, with what to fill in
  below each (a pack names them in `required`), then Add anyway and Test
  anyway go on.
- Site packs can describe how their clusters log in: `[login]` for all of the
  site's clusters, `[[clusters]]` for each (name, host, jump host, keys, ssh
  options, the command before the login, programs it needs, what to do once).
  Entries that are not right are left out (logged). The packs of CSCS Alps and
  JSC have them, from docs.cscs.ch and JSC's access pages.
- SSH connections with full settings: a jump host is offered the tab's identity
  files too. With `ssh -J` the options of the command line (`-i`) reach only the
  destination, so a jump host that wants the same key (CSCS: `ela.cscs.ch` with
  `~/.ssh/cscs-key`) refused the login. One jump host with identity files now
  goes through a `ProxyCommand` with them; several, or your own `ProxyCommand`
  or `ProxyJump`, stay as they were.
- Site packs (what slurp knows about CSCS Alps, JSC's clusters, …) are
  versioned on their own: each has a `schema` (its format; a pack of a newer
  schema than slurp reads is left out) and a `version` (the date of its
  content). The rule catalogue and the tab's overview say which pack applies
  to the tab, its version, and whether it is built in or yours; About slurp
  and `slurp --version` list all packs slurp reads, with their versions. They moved to
  `src/slurp/sites/packs/` (your own stay in `~/.config/slurp/rules/`).
- New rule Q08: core dumps in `$HOME`. A crash writes its core file into the
  program's working directory: where sbatch was run (or `--chdir`), changed by
  the script's `cd` or `srun --chdir`; where the program or the script is does
  not matter. Said when the programs run in home (or project storage) while
  core files are allowed (the script's `ulimit -c`, else the login shell's,
  which Slurm passes on to the job), and when core files are there already:
  how many, how big, whether after the job started, and which of these put
  them there (an error from 1 GB in home).
- Icons in the browser: the page waits for the icon font before it draws
  (at most 3 s). The terminal of the page keeps each glyph as first drawn:
  icons drawn before the font came stayed boxes until a hover drew them again.
- Icons in the terminal: an icon font installed by an older slurp is updated
  at the start (said: restart the terminal, all its windows). `--install-font`
  says that a new window is not enough for GNOME Terminal or Konsole.
- Web links: when a web link expires, the browsers that came in through it
  lose slurp at once, and a reload with its token gets nothing. Before, only
  new logins stopped: a browser kept working past the lifetime (its session,
  and with it the tunnel and the web view, stayed open). Through Cloudflare
  the tunnel no longer waits 30 s for open browsers when it ends.
- Endpoints: a tab's kind is *ssh (cluster tab)*.
- A new SSH connection looks like the forms of the endpoints: its name first
  (the tab's name; empty: the destination, for a `~/.ssh/config` Host too),
  and the buttons Test, Cancel, Add. Editing a tab can rename it. A new
  endpoint's button says Add too (Save when editing).
- Transfers: a direct route (push, pull) asks in step 4 how it logs in to the
  other cluster: by itself, with a temporary key, or with your login now. Your
  login: for a cluster that asks a password or a one-time code, you answer in a
  terminal on the cluster that runs rsync (Log in now…, or Establish connection
  in the transfer's subtab; Run now does it first); the connection stays open
  there until 2 hours unused or Disconnect, and rsync goes through it. Not as a
  transfer job. The flow picture shows the login. slurp never copies your own
  keys or passwords to a cluster.
- Transfers: the temporary key is kept to the transfer's folder where the other
  cluster has rrsync (a pull only reads the sources' folder, a push only writes
  to the destination); without rrsync the wizard says it could run rsync on all
  your files there.
- Transfers: a run with the temporary key no longer ends at once with "cannot
  log in": the login tried before rsync ran `true`, which the key refuses (it
  runs only rsync); now only the login itself is tried.
- Categories: hide the jobs of a category in the job list (Hide jobs in this
  category in the job list, `h` in the categories window; the categories in it
  too). The status line says how many jobs are hidden; Show jobs in this
  category in the job list brings them back, `cat:` in the filter shows them.
- Categories: rules put jobs in a category by their name, when the job list
  loads (`ci-[0-9]+` into `CI`). Each takes new jobs only, the jobs in no
  category, or all jobs (also moved out of another category); it looks at
  each job once, so one taken out by hand is not put back. The rules window
  (`u` in the categories window) shows how many jobs of the job list each
  matches; Apply now puts them in at once. The form shows the matches as you
  type.
- Check for updates in the ☰ Menu: asks PyPI right away (also with the check
  at the start turned off). A newer slurp shows how to update it, a skipped
  version too; otherwise it says that this is the newest, or that PyPI did not
  answer.
- Transfers: a transfer job that waits in the queue is no longer taken as
  ended by the result of the run before it. It "ended" at once with the old
  exit code, and an rclone job's keys were removed before it started (rclone:
  "didn't find section in config file"). A new run starts without the old
  result, and a result of another job is not this run's.
- Transfers: runs on a cluster say why they failed. rclone's plain-text errors
  (an option an older rclone does not know, a remote it cannot make) were
  dropped, so a failed run said nothing; now they are the run's errors and
  message. The run's log names the rclone and its command, and a failed
  run writes its log into its output (a transfer job's `job-<id>.out`).
- Directories: **Shell here** (`s`) opens a shell in a subtab that starts in
  the directory shown (your login shell, on the cluster or this machine).
- Transfers: the root of an S3, SMB or WebDAV endpoint as the source (Choose
  this folder at its top) copies all of it; rclone's filter matched nothing
  and the run ended "done" at once.
- Endpoints: an endpoint's window says what its server is, without changing
  anything: WebDAV and S3 software from their headers (Nextcloud/ownCloud
  version from status.php, WebDAV classes, the bucket's region), SMB the
  dialect, signing, encryption, logins and Samba (an SMB2 negotiate), the
  space where the server tells, Globus what it knows of the collection.
- Transfers: editing a transfer from S3, SMB, WebDAV or Globus shows its
  sources in step 1 (and what goes where in step 2); the list stayed empty.
- Transfers: rclone on this machine reaching a cluster over slurp's SSH runs
  the cluster's sftp-server behind a marker, so login scripts that print
  text (a chatty `.bashrc`) no longer break it ("packet too long"); copies
  both ways and Verify tested.
- Transfers: a transfer job of rclone on the cluster with the cluster as the
  destination (from S3, SMB or WebDAV) looks up your accounts and fills in
  the transfer partition of that cluster (the account list waited for ever).
- Endpoints: Enter (or a click) opens an endpoint's window: a cluster tab's
  connection window, or for S3, SMB, WebDAV and Globus a window alike (address,
  settings, secrets as there or missing, connection and last test, the
  transfers using it, the course of its tests; Test, Edit…, Disconnect, Copy
  address). The connection window's Mount… maps the drive of its own tab.
- Transfers: the route in the list and in the runs says what moves the data
  first: `rsync · relay · in slurp`, `rclone · on the cluster · transfer job`,
  `Globus · at Globus`; rclone here reaching a cluster over slurp's SSH:
  `rclone · relay · in slurp`.
- Transfers: rclone on the cluster also where only the transfer partition's
  nodes have rclone (not the login nodes): it runs as a transfer job, and the
  wizard checks for rclone on a node of the partition first. The job test
  (`sbatch --test-only`) of an rclone transfer job works again.
  Editing such a transfer set up to run detached offers only the transfer
  job; Run now of one still set to detached says to choose it.
- Transfers: an rclone run that fails says each cause once (without rclone's
  retry summaries and times), no longer calls exit 1 a usage error, and
  explains an SMB server whose reads rclone cannot take (impacket's test
  server).
- Transfers: between a tab and S3, SMB or WebDAV, rclone can also run on
  this machine and reach the cluster over the tab's SSH session (sftp, no new
  login): for clusters without rclone. Needs rclone 1.64 or newer here; the
  check recommends rclone on the cluster where it is there.
- Transfers: the flow picture names an SMB share and WebDAV as such (both
  were labelled S3).
- Transfers: **New folder…** checks the new folder can be written (a test
  file written and deleted in it), on every endpoint. On S3 a folder could
  not be made and no error was said (S3 has no empty folders: rclone's mkdir
  does nothing there, even without write rights); now a refusal is said, and
  the new folder is shown in its folder until something is copied into it.
- Transfers: the pickers of the source and the destination (Browse…) have a
  **Reload** button (`r`): the folder shown is listed again, the marks kept.
- **Run before login**: what the command exports (e.g. `eval "$(ssh-agent -s)"`)
  is in the environment of the login. New box **only when the login fails
  without it**: first a login without the command that asks nothing; only if
  it fails, the command and the login again (a certificate that is still
  valid is not made anew). **Check…** goes the same way.
- A login the server ends after **too many authentication failures** (an
  agent with many keys offers them before the configured one, e.g. a CSCS
  certificate) is tried once more with only the configured keys
  (`IdentitiesOnly=yes`), and slurp says how to keep it so in
  `~/.ssh/config`.
- The overview's **Disconnect** shows its whole label again.
- The overview no longer looks connected while a tab connects or reconnects
  (a login that fails, e.g. on a host key that changed): no Jobs and no
  health then, what ssh printed last (a changed host key said plainly), and
  **Abort** instead of **Disconnect**.
- **Transfers**: data from one tab to another (cluster to cluster, or this
  machine), with rsync over the tabs' own SSH sessions: Menu → Transfer
  data… (`T`) sets one up in a wizard (source, destination, options, the
  route with its check, summary: Add); sources may be patterns (`/path/to/dir/*.h5`:
  each match). The check (it changes nothing) says what remains to
  copy, the room on the destination (free space, quota, a purged scratch),
  and which routes work, each with its measured speed and an estimate: the
  same filesystem, direct (one cluster logs in to the other by itself;
  opt-in: a temporary key, restricted to rsync, that expires), or the relay
  through slurp (always possible: the clusters need not reach each other).
  Large transfers are pointed to Globus where sites offer it. A transfer
  runs in slurp, detached on the cluster, or as a transfer job (a site's
  transfer partition, e.g. `xfer` on Alps; its progress in `progress.json`),
  each time you click Run now (a transfer can be added even when its route
  did not pass the check: Run now checks first). There are no schedules:
  **Copy as a command** gives the rsync (or `sbatch --wrap`) line of a run
  for scrontab or cron. It is idempotent: a run
  copies only what is missing or changed, goes on from half-copied files,
  and never deletes. The tab **Transfers** (there while transfers exist)
  lists them; each has a subtab with its progress (rate, time left, files),
  what happens if slurp closes, its runs and its log; Pause (a transfer job:
  cancelled, after a warning), Continue (a new run or job), Run now, Edit.
  Its source and destination are **endpoints**, shown as cards with their
  state (connected, needs login, tab not open) and a button for what they
  need; Run now waits until every endpoint is connected. This machine and
  every open tab are endpoints; Menu → Endpoints… lists them with their
  state and how many transfers use each (deleting one in use is refused).
  **Globus collections** are endpoints too (Endpoints → New endpoint…; a
  tab can be linked to its site's collection): a transfer between them is a
  Globus task that slurp submits and follows (also across a restart; the
  data does not pass this machine); Pause cancels the task, Continue
  submits a new one. One Globus login (its token only in the system
  keyring), with the consents collections need. New extra `transfers`
  (keyring, globus-sdk), also in `all`.
  **S3 buckets** (AWS or S3-compatible) are endpoints as well: their keys
  only in the keyring, Test with a write test for destinations; rclone
  copies on this machine (this machine or another bucket) or on the
  cluster of a tab (detached or as a transfer job, after you agree to send
  the keys there for each run: read and deleted when the run starts), with
  its progress, Pause, Continue, Verify (`rclone check`) and Copy as a
  command (the keys as placeholders).
  **SMB shares** and **WebDAV folders** (Nextcloud, ownCloud, SharePoint,
  …) work the same way through rclone: their password or token only in
  the keyring, obscured for rclone.
- Rule packs: `transfer_partition`, `transfer_hosts`, `globus`,
  `login_node_limits` (transfers).
- Progress: only lines like the progress count (the structure of the
  line, its numbers aside): a `checkpoint 1/1 saved` in the log is no
  longer taken for the progress and no longer breaks the current pace.
  N must stay the same too (a `step 1/50` among `step k/100` is not the
  progress). Structure and N are kept from read to read; a new kind counts
  once it repeats after it (another phase: its pace starts anew).
- A text file's status is two lines: its path and size (a long path wraps), then what is shown and
  whether it is followed, which a long path hid before.
- The subtabs of a tab are kept for the next start: its job and array
  windows, files and directories, the categories, the guides and the rule
  catalogue are there at once (muted); a click before the tab is connected
  says to connect first and shows the overview; once connected, each opens
  in its place, and the one shown before is shown. Shells are not kept.
  After a run that did not end cleanly (a crash, killed), or when what was
  kept cannot be read or opened, slurp starts without them, and says so.
- The overview is the first subtab of every tab, always there (it cannot
  be closed): **Overview** at the left of the subtabs shows it any time;
  with all other subtabs closed it is the only one.
- Links: **Extend lifetime…** (instead of *Extend 1 h*) asks how much
  longer: 1, 2, 4, 8, 12 hours, a day, two, a week, added to the link's
  end, and says until when. A link without a time limit has no such
  button.
- The job window's progress and diagnostics (the runtime queries and the memory plot) have titles of their own
  (**Progress**, **Diagnostics**), like Checks, Files and Steps.
- **Options** (`F3`) → *Progress of jobs*: how much of the end of a file
  is read for the progress (KiB, of it the last lines), and over how many
  progress values the current pace goes; high values are said to slow the
  job list and the job window down.
- In the notes of categories and jobs, web addresses and the paths that
  exist on the cluster are links: a click opens the page, or the file or
  directory in slurp.
- The progress file window's filter takes patterns (`run_123*.log`,
  `step_??.out`); directories stay listed, and the filter stays when
  going into one.
- The cancel dialog's job to name (the duplicate, the job it depends on,
  the one that replaces it) is a searchable list of all jobs of the job
  list: type an id, a name, a state, a directory; the jobs that look the
  same come first (★).
- The text file view has no `l` (open in `less`) any more: it pages like
  `less` itself.
- The array window opens the job window of a task in a subtab of its own
  (a click on an id in By state, or on a task in Tasks).
- Fixed: the **Array** line of a task's job window did nothing when the
  task was opened from the array window (it showed the subtab already
  shown); it opens the array window in a new subtab now, and so does the
  **Array** button.
- **Progress file…** opens a window with the directory listing instead
  of the directory browser: type a path, filter, and for the file under
  the cursor its end and whether it has progress in it.
- Cancelling a job or an array asks why: a list of the usual reasons
  (submitted twice, with the jobs that look the same to name the one that
  stays; the program hangs; wrong resources or account; a job it depends
  on failed, with `--dependency` and the guide; a bug, wrong input,
  replaced, too slow, out of memory or quota, waits too long, the
  cluster, not needed, a test) or your own words. Kept with the job on
  the cluster; shown in the job and array windows and in the categories
  window.
- Jobs have notes, in Markdown, like categories: **Notes…** (`o`) in the
  job window; shown there rendered, kept on the cluster.
- Large text files (logs of millions of lines) work like `less`, without
  being read as a whole: scrolling past the part shown reads on (a window
  of 4 MB at most), `g` / `G` jump to the start and end, `:` to a line or
  a percentage, `/` searches the whole file (`grep` on the cluster);
  `Space` / `b`, `j` / `k`; the line numbers are the file's. Before, only
  1 MB (about 10000 lines) was shown, more with `A` only upwards.
- The categories window opens a job (or an array) in a subtab of its own.
- Submit… and Run array say which ids an array range gives, the first
  and the last, and warn when a step misses the end (`1-100:2`: the last
  id is 99, not 100).
- Checks: paths of a script must not only exist but be readable. P02 says
  when a sourced file, an input or a Python script cannot be read (no r)
  or a `cd`/`--chdir` directory cannot be entered (no x); P03 a script run
  by path that is executable but not readable; P07 an environment you may
  not read; P01 a log directory you cannot enter; S02 an interpreter that
  is not executable. Each says how to get the permission.
- The job window of an array task has an **Array** line: a click opens
  the array window, in a subtab of its own.
- The job window: a click on the job's category opens the categories
  window at that category, in a subtab of its own.
- Categories have notes, in Markdown: **Notes…** (`o`) in the categories
  window; shown there rendered, under the numbers of the category.
- The job list, the job window and the array window refresh by themselves
  every 60 s (`"refresh_seconds"` in the config; counted from the last
  load, `r` too); **⟳ 0:42** in the title bar counts down, a click there
  switches it off (**⟳ off**) and on again (kept).
- **Check…** of an SSH connection (the add dialog, SSH settings…, the
  connection window) opens a window with a terminal and goes as the tab's
  login: what needs no login, the command before the login, the login
  itself, where you answer what it asks (passphrase, password, code, a new
  host key), then the verdict and the findings with ssh's log. Fixed: with
  much output the dialog's buttons were out of reach; the dialog keeps
  them in view.
- New rule S10: Slurm variables the job does not get. Slurm sets some only
  when the job asks for something (`$SLURM_ARRAY_TASK_ID` in arrays,
  `$SLURM_CPUS_PER_TASK` with `--cpus-per-task`, `$SLURM_MEM_PER_NODE` with
  `--mem`, …): used without it they are empty (a warning for a job, a hint
  for a script, which may still get it on the command line); a `SLURM_`
  name close to one Slurm sets is a typo. A default (`${…:-1}`), a test
  (`-n`) or the script setting it is fine. S06 knows the variables only the
  job's environment has (`SLURMD_NODENAME`, `ENVIRONMENT`, …).
- New rule Q07: the job's logs (`--output`, `--error`, or the default
  `slurm-%j.out` in the working directory) are in `$HOME`, `$PROJECT` or
  `$STORE`, not on `$SCRATCH`; the fix names the scratch path to use (a
  warning from 128 tasks, else a hint).
- New rule P09: the program that srun (or mpirun) starts on many tasks, or
  an interpreter's script, is in `$HOME`, `$PROJECT` or `$STORE`, not on
  `$SCRATCH`: at the start all ranks read it at once (a warning from 128
  tasks, a hint from 16). Fix: copy it to scratch, or `srun --bcast`.
- A newer slurp: at the start slurp asks PyPI (at most once a day, in the
  background, offline nothing), says so and shows **⬆ slurp <version>** in
  the title bar; it opens what changed, how slurp is installed here (pipx,
  uv tool, pip, a git checkout) and the command that updates it (Copy),
  then to start slurp again. Skip this version; `"update_check": false`.
- **Run before login** (a tab's SSH settings, also for a `~/.ssh/config`
  destination): a command on this machine before every login, e.g. one
  that signs a key (`cscs-keygen`, `step ssh login`); it runs in the login
  pane, where the user answers it (Ctrl-C ends only it), then the SSH login
  follows as usual.
- Runtime diagnostics open in a subtab of their own (one per job and node;
  asked again, it measures again), not on top of the job window.
- The job window's progress has a **?** next to Progress file…: what the
  progress is and why it helps, what it needs (a file with n/N or M% lines,
  best the output, written unbuffered), how much of the file is read (its
  last 64 KiB, 600 lines), and how the current and the same pace are
  worked out.
- The overview of a cluster's tab has **SSH settings…** (below Connect and
  Disconnect): its destination or full SSH settings, filled in, the blocks
  of `~/.ssh/config` that apply and what `ssh -G` makes of it all, Check;
  Save changes the tab, the next login uses it.
- Links (web, drive, shell) show when they started and how long they are
  still valid: **Started** and **Valid** in the connection window's links
  (sessions: when they started) and in the link window; until when, or
  until slurp quits, the relay's end if sooner (pinggy's hour), yellow in
  the last five minutes.
- A web link that ends: the title bar counts down to it (⏱, left of **?**;
  a click opens the link), when it takes no more logins or its relay ends
  the tunnel (pinggy's free hour). Five minutes before, a warning: **Extend
  by 1 h** for its time limit; for the relay's hour what happens and how to
  avoid it.
- **+** (a new tab): the SSH destination, a Host of `~/.ssh/config`, stays
  the main way (now suggested as you type); as a fallback the **Full SSH
  settings**: host, user, port, jump hosts, identity files, more `ssh`
  options, the tab's name, kept with the tab and used by its login.
  **Check** (also in the connection window) tries the connection without
  asking anything and writing nothing: what ssh makes of it, the keys,
  name, port, server, host key and a login; precise findings (works /
  the login asks / what is wrong) with `ssh -v`'s log. A tab can be added
  checked or not.
- **Query runtime diagnostics…** replaces Query current memory in the job
  window: on which node (all, or one: radio buttons), then a window with
  what the job does there, measured over one second: memory (its cgroup and
  limit, out-of-memory kills, PSS/RSS, the node as `free`, swap), CPU (the
  job's CPUs busy, the node's use and load), GPUs (memory, busy, bandwidth,
  temperature, power, clock), I/O, local disks and the busiest processes;
  what looks wrong in red or yellow; **Again** (`r`).
- The job window's progress shows only the estimate on the current pace;
  the one on the average pace since the start only while there are too
  few updates for the current one.
- The job window's **Shell…** is in its button bar (with Cancel job,
  Restart job, …), for a running job; it asks on which of the job's nodes
  (radio buttons) and where the shell opens. It was at the end of the
  window, under Run on the nodes.
- Where a text file opens depends on where from: a job's output, error and
  progress file (the job window, the job list's Err) at its end, followed
  while the job runs (an ended job's at its end too, not followed); the
  directory browser, a path in a text and the files of the script at the
  top, not followed.
- Fixed: the **Shell** button of a running job's window opened the
  categorize dialog (its handler was on the wrong method since categories
  came); `s` worked.
- The job window keeps the progress file of a job that ended: the last
  `n/N` or `M%` line of its file (where it got to: a failed job at
  `873/1000`) and how it ended, instead of an empty bar of its end state;
  **Progress file…** picks another file for it too.
- Query current memory shows the right numbers. Memory is in binary units
  (MiB, GiB) as `free -h` and `nvidia-smi` show it (it was decimal GB: an
  80 GB GPU of 81559 MiB showed as 85.5 GB). CPU: the job's cgroup (what
  Slurm counts against `--mem`, with its page cache), else the PSS of its
  processes (RSS counted shared memory in every process), with PSS, RSS and
  each node as `free` shows it. GPU: the job's processes, or the used
  memory of its GPUs where the driver reports none per process (`[N/A]`; it
  counted 0), and every GPU's used/total as in `nvidia-smi`. The memory
  watch's file has `cpu_job_bytes` (was `cpu_rss_bytes`).
- A drive mapped on Windows (the slurp helper) is named `user@cluster:/path`
  in Explorer, not `slurp (\\sshfs.r\slurp@localhost!8000\users)`: the link
  says whose files where, the helper sets the name after `net use` and
  removes it with the drive. Set the helper up again for it.
- Map a directory… on this machine: **Directory** chooses the directory of
  the cluster from a list (home, scratch, project, …, those set on the
  cluster) or as a path typed in; before, it was always the login directory.
  It is remembered per tab and mounted again after a reconnect; one that
  does not exist is refused.
- The menu's **Login directory as a drive** is now **Map a directory…**
  (`F`), next to **Open a directory…** (`d`).
- The job window has a **Reload** button (as `r`): the job, its files and
  progress from the cluster again; it says *Reloading …* meanwhile.
- Progress also from `M%` lines (0 to 100, integer or not: `45%`,
  `12.5 %`), where a line has no `n/N`; shown as a percentage. A line with
  both (as tqdm writes) gives its `n/N`.
- Submit… in the script view shows the `sbatch` command to edit, with an
  **Array** field for an array job (`1-100`, `0-9:2`, `1,5,7`, `%50`): it
  writes the command's `--array` (an edited command keeps its other edits),
  says how many tasks, and warns when the script never uses
  `$SLURM_ARRAY_TASK_ID`.
- A text file opens at its top; a large one shows its first 1 MB (`G` or
  `f` read its end). A log that is followed (a running job's) still opens
  at its end.
- The directory view searches names (`/`): a part of them or a pattern
  (`*.out`), here as you type, or with **Subdirectories** (`Ctrl+R`) in all
  directories below, in the background (on a cluster a round trip per batch
  of directories): the results come in with their paths while the window
  stays usable; `Esc` stops the search, then shows the directory again.
- The rule catalogue has a search (`/`, at the top): only the rules with all
  its words (id, title, texts, example), as you type; `Esc` shows all again.
- Rules by software stack: the module rules (E01, E04) apply on clusters
  with environment modules, the uenv rules on clusters with uenv, found with
  the cluster's facts (or a rule pack's `stacks`). A module rule applies in
  part to a uenv's modules view (`--view=modules`): E01 asks for versions,
  not for `module purge`. The rule catalogue says where each rule applies
  and greys out the ones that do not apply on the tab's cluster.
- New uenv rules: E06 (a uenv without version or tag; proposes the one
  pulled), E07 (a uenv without a view), E08 (`module load` on a uenv cluster
  without the modules view).
- E04 (modules that cannot be loaded) in a job with a uenv: the module
  loads are replayed in the uenv, as the libraries are; when the uenv cannot
  be used, P05 says the module loads are not checked either. Tested with a
  module only the uenv's modules view has.
- New rule E05 (error): the script's uenv (`--uenv`) is not pulled. A job
  can only use a uenv in your repository; `uenv image ls`, run with the
  environment check, lists them. The finding has the `uenv image pull`
  command. Labels match as uenv does: name, version, tag, `@system`,
  `%arch` or an image id; several uenvs and mount points too.
- The environment check also replays `conda activate`, `mamba activate`,
  `micromamba activate`, `spack load` and `spack env activate`: a program of
  such an environment was checked without it (P05: libraries missing).
- The environment check (P05: shared libraries with `ldd`; P06, B02, E04)
  runs in the job's uenv: with `--uenv` and `--view` the replay of the
  script's setup runs in `uenv run` with them, as the job does. Before, it
  ran without, and every library of the uenv was reported missing. Without a
  `uenv` command on the login node, or a uenv that does not start, P05 says
  the libraries are not checked. In a container (`--environment`,
  `--container-image`) the programs are not looked at (and E04 does not
  report its modules).
- slurp in your browser: `Ctrl+C` (`Cmd+C`) copies the text you marked. The
  page now writes it to the clipboard itself, in the key's event; before,
  the copy went through OSC 52, which browsers refused outside HTTPS and
  often outside a key press.
- Closing the tab or subtab shown goes back to the one shown before it, not
  to its neighbour (a tab) or the job list (a subtab).
- **Open a directory…** (the menu, `d`; was Login directory) asks which one:
  your home (the default), scratch, project, … (`$SCRATCH`, `$PROJECT`,
  `$STORE`, `$WORK`, those set on the cluster) or a path. Each time in a new
  subtab. The directory view shows its path as an input (edit it, Enter goes
  there) with buttons for home, scratch, project, … next to it.
- The directory view shows the permissions of each entry (as `ls -l`, a `+`
  with extended ACL entries), owner and group, the extended ACL entries
  (`getfacl`), and what you cannot do with it: **no read** (red) or **no
  write** (yellow), as the cluster answers for you (groups and ACLs count).
  The same for the directory itself above the list. On a cluster still in
  one round trip.
- The script view has **Reload** (`Ctrl+R`): it reads the script from the
  file again and checks it, also while you edit (the file goes into the
  editor, which stays editable; unsaved changes are asked about first). It
  replaces Revert, which was only there while editing and ended the editing.

## 0.8.1 (beta), 2026-11-17

- On PyPI as `slurp-ui`: `pip install "slurp-ui[all]"` (or `pipx install`); the
  command stays `slurp`. A tag `v<version>` publishes a release.
- Files and directories always open in a subtab of their own, wherever they
  are opened (the files of a job, a path in a file, a file in a directory);
  where they were opened stays as it was. Opening one again shows its
  subtab. A folder entered in a directory view stays in that subtab (`←`
  goes back).
- A plain button (Close, Cancel, a tab not shown, …) has a box of its own, a
  shade lighter than the window, like the coloured ones: before, only its
  word showed, and the coloured button next to it looked much bigger.
- Icons in front of tabs, buttons, menu items, the states of jobs and the
  files of a folder: the Material Design icons of Nerd Fonts, every one a
  cell wide. A terminal draws them from slurp's icon font (8 KB): install it
  once on the machine of the terminal you look through with
  `slurp --install-font` (a Nerd Font works too); the browser view loads it
  itself. **Options** → **Icons**: icons (the
  default), Unicode symbols (no font, but uneven in most fonts), or none.
- The header (slurp and its version) is the top line, above the tabs, and has
  **☰ Menu** at its left, in every window (it was in the job list's toolbar
  and the overview).
- **Quota** and **Health** are windows again, not subtabs: they open over the
  job list or the overview, `Esc` or **Close** closes them.
- Quota, Health, Categories and the window of a job array no longer cover the
  whole screen while they load (Textual's loading indicator took every click
  until they were done).
- The menu (`F10`) has **Job list** (`j`), so it opens from the overview's
  menu too.
- slurp no longer logs in at the start: a cluster tab shows **Connect** in its
  overview. Only a tab added with `+` logs in right away. Connected, the
  overview has **Disconnect**.
- The job list shows only **Done: current pace**; the *same pace* column is
  gone (the job window still shows both estimates).
- The `--ssh` option is gone: `+` adds a tab for a cluster, and slurp starts
  with the tabs of the last run.
- Without Slurm on the machine of a tab (no `squeue`), the job list says so
  in its middle, with what to do (a tab for a cluster with `+`), instead of an error notification for every Slurm command at
  each load. `r` looks again.
- The documentation is a website now, <https://chaoos.github.io/slurp/>
  (Material for MkDocs): the manual is split into pages (the overview, the
  job list, the job window, …, shells and drives, the helper, web access,
  development), with search and the changelog. GitHub Actions builds it for
  every push and pull request (`mkdocs build --strict`: a broken link fails)
  and publishes it from main. The README is a short start page; `.[docs]`
  installs MkDocs.
- A tab starts with no subtab open, and then shows its **overview**: in its
  middle the cluster in a line (site, Slurm version, nodes and partitions),
  its health (healthy, degraded or unhealthy, and why), the SSH session, and
  **Jobs** (with how many run and wait; *No Slurm available* where there is
  none), **Quota** and **Health**; not connected, **Connect** with what
  happened to the connection. The job list is a subtab like the others, with
  a `✕` (and `Ctrl-W`); when the last subtab closes, the overview shows again.
  Cluster info is called **Health** (`C`). *At the start a tab shows* in
  Options keeps the job list open from the start (`"start_page": "jobs"`).
- The buttons of the job list's toolbar are a menu now: **☰ Menu** (`F10`)
  has cluster overview, quota, scratch, shells, the login directory and drive,
  interactive job, new job script, categories, web access, guides, rule
  catalogue, options, about and quit, each with its key. The toolbar keeps
  Reload and the choices of the list. Textual's command palette (and its ⭘ at
  the top left) is gone; themes are chosen in Options (`F3`).
- Web links (this slurp in a browser) belong to no tab: the connection
  window of every tab lists them, not only that of the tab they were made in.
- The slurp helper for Linux: **Open on my computer** in a link window, the
  password, and a drive is mounted (sshfs, `~/slurp/<link>/<folder>`) and
  opened in the file manager, a web view opens in the browser, or a terminal
  window opens with the shell, as the Windows helper does. One Python script
  (only python3 needed), set up once from **Set up the helper…** (tab Linux):
  a setup to download or one line to paste; dialogs with zenity or kdialog,
  desktop notifications, `slurp-helper list` / `stop`.
- Helper links of an own relay given as `user@host` were refused by the
  Windows helper ("no valid 'rh'"): the link now carries only the host there.
- Switching to a tab without an SSH session no longer logs in right away:
  its job list shows a **Connect** button in the middle (a bar above the jobs
  from last time, if it has some). A click on the active tab logs in, too.
- Back on a tab with jobs after one without Slurm, the job list has the focus
  again (it was drawn in the unfocused colours).
- In a browser (`slurp --serve`, or the browser view of the session holder),
  a web page (a site's status page, a link in the help or the checks) opens in
  a new tab, so the page with slurp stays. The links in the help and the checks
  open in that browser now, not on the machine slurp runs on.
- All buttons are compact (one line, as wide as their label): the toolbar of
  the job list, the job window, the dialogs and the other windows had a mix of
  three-line and one-line ones. The toolbar of the job list fits in one row
  with its choices.
- The tagline is "All of slurm in one slurp" (was "Slurm at a glance").
- slurp could end right at its start with an error (no attribute "main")
  when its 0.25 s timer came before the job list was shown.
- Save to a file (the copy window) uses the cache directory as it is when
  saving ($XDG_CACHE_HOME), not as it was when slurp started.
- An array task's progress file: when the files of the other tasks are
  guessed from it, a number in the directory that happens to equal the task's
  index (`run1/`, `pytest-1/`) is no longer taken for it, when the file name
  has the index or the job id.
- slurp has its own repository (https://github.com/chaoos/slurp); it no
  longer needs `slurm.py` and the other modules of the scripts repository it
  started in.
- slurp is a Python package to install (`pyproject.toml`): `pip install
  ".[all]"` gives the `slurp` command (and `python -m slurp`); `pipx install`
  works without a clone. The optional features are extras: `links`, `hdf5`,
  `web`, `all`. `requirements.txt` is gone, and `python3 slurp` from the
  checkout no longer works without installing. slurp starts itself again (the
  session holder, the app under it, `--serve`) as exactly the same copy,
  installed or not.
- The changelog is at the top of the repository (`CHANGELOG.md`), the manual
  is `docs/manual.md` and its images are in `docs/images/` (they were in the
  package directory); `python tools/make_logo_files.py` writes the logo files
  (was `python -m slurp.logo`). The About window links both.
- The code is in `src/slurp/`, in subpackages by what it does: `cluster/`
  (Slurm, the jobs and their files), `checks/` (the checks of batch scripts;
  the built-in rule packs are `checks/packs/`), `links/` (shells, drives and
  web views on your own machine, the session holder) and `ui/` (the app and
  its windows). Your own rule packs stay in `~/.config/slurp/rules/`.
- The tests are in the repository (`tests/`, run with `pytest`), with a
  GitHub Actions workflow: the unit tests, and the lab tests that drive slurp
  against a fake Slurm cluster behind a local sshd.
- The job list is kept on this machine after each load: a start shows it at
  once, and when the cluster cannot be reached it can still be browsed and
  categorized (the changes reach the cluster with the next load); the status
  line says it may be outdated.

- When the login to a cluster fails (or the connection is lost), slurp says to
  check its site's status page, as a link: for CSCS https://status.cscs.ch,
  for JSC https://status.jsc.fz-juelich.de/ (the rule pack's new key
  "status"); in the status at the bottom right and in the connection window.
- Rule packs for JSC's JURECA, JUWELS, JUSUF and JEDI: their documentation
  (for the guides) and the status page.

- Categories of jobs, like folders (`project X/production runs`): mark jobs
  in the job list (`m`), put them in a category (`c`, a new one is made); a
  Category column, `cat:` in the filter; the Categories window (`K`): the
  tree, each one's numbers (jobs by state, node, CPU and GPU hours, when,
  where) and its jobs, also old ones; new, rename/move, delete; "not
  categorized" (the jobs of the job list in none, `cat:-` in the filter). Kept
  on the cluster, per Slurm cluster.

- Web links through Cloudflare: a quick tunnel (cloudflared, no account; slurp
  asks, then downloads it once, and the link window shows downloading and
  installing it) gives the web view a public https address that opens in any
  browser, with nothing to install on your side and no password.
- The web view needs the token in the URL every time; no cookie from an
  earlier visit opens it (each page load gets a one-use ticket).
- In the connection window, the web session of the browser you are on is
  marked "this view"; disconnecting or revoking it warns first.
- The links list has a health column for every link and session (as for the
  SSH login: a heartbeat, reconnects); a drive lists the folders its clients
  mounted, with their reconnects.
- **? slurp** at the top right: slurp in general, its version, the machine it
  runs on (Copy details for a bug report); also "About slurp" in the palette.
- The Windows helper has one window: the connections, and below them the one
  selected with its settings and steps (no window per connection any more); a
  right click on a row: open, map another folder, unmap one, open another
  shell, reconnect, disconnect, logs, copy the details, remove. The
  "Helper ..." button is gone (the tray's menu has the helper's settings).

- In the browser, a download (Download the setup of the Windows helper)
  opens in a new tab: slurp's page stays; if the browser blocks the tab, a
  banner has the download to click.
- Closed links say which way they went: "closed, was via ssh-j.com".

## 0.8.0 (beta), 2026-11-15

The first version with a number. What slurp has at this point:

- Jobs: the list (queued, running, finished) with filters and state, the job
  window (details, steps, logs that follow as they grow, progress with
  estimates), cancel and restart (as submitted, or edited), arrays run again
  with another range, interactive jobs.
- Files and nodes: the directory browser, Markdown, HDF5 and text views,
  shells and commands in slurp on login nodes and on the nodes of running
  jobs.
- Clusters over SSH: one tab per cluster, and the local machine; storage
  (quota, old files in scratch).
- Checks: batch scripts and jobs against the rule catalogue (`slurp check`
  without the UI).
- One slurp, several views: the session holder keeps slurp running, terminals
  and a browser attach to it; remote web access through a link.
- Shells and drives from your own terminal: one-time links (a password or a
  key, uses, expiry) through a relay of your choice: direct (no relay),
  ssh-j.com, serveo.net, pinggy.io, sshreach.me or your own SSH server.
- The Windows helper (tray): opens slurp links with one click and the
  password; shells (the terminal opens by itself), drives (SSHFS-Win, several
  folders: $HOME, $SCRATCH, $PROJECT or typed in), the web view; its window
  shows the connections, with reconnect and disconnect.
