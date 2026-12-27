+++
title = "Building my own terminal session manager"
description = """
I already have a terminal and a window manager I love, so I don't need tmux to
be another one of each. Building rmx: persistent sessions, in groups, never
redrawn.
"""
date = 2026-12-25
draft = false

[taxonomies]
categories = ["Devlog"]
tags = ["rmx", "rust", "tmux", "rex", "zmx"]

[extra]
discuss.telegram = "https://t.me/uchou_logs/33"
discuss.x = "https://x.com/0x_uchouT/status/2137519303931142255"
+++

I've been building my own session manager, [rmx], with a few features that I
love:

- **Pass through, never redraw.** What a program writes reaches your terminal
  as it was written, so that terminal emulators' capabilities can be fully
  utilized. See also [you might not need tmux].
- **Groups, the niri way.** Sessions of a group sit side by side, and groups are
  stacked. `h`/`l` move within a group, `j`/`k` between groups, like windows
  and workspaces in [niri].
- **Composable picker.** rmx has a built-in hotkey to open a popup program, and
  no idea what that program is. It borrows the terminal and talks to rmx
  through the same CLI you use. Mine is a shell script around [fzf].
- **Lightweight and blazing fast.**

It looks like this:

```sh
rmx attach work      # the last used session of the group, or a new one
rmx attach work:+    # one more session in it
rmx ls --tree        # everything, by group
```

![popup picker with fzf](picker.png)

## Why not tmux, Rex...?

Let me introduce my daily workflow first. I live in the terminal. I ssh from my
local terminal emulator ([kitty]) into a devel machine in my homelab and stay
there all day, with several things going on at once.

I used to use tmux for session persistence and for juggling those things. It
works pretty well most of the time, but something about it always felt
uncomfortable. The author of [zmx] has the same concern, and explains it better
than I can in [you might not need tmux]. I recommend reading it. It is also how
I got to know zmx, and fell in love with it.

In short, tmux is a terminal inside your terminal. It reads what programs
write, keeps a screen of its own, and draws that screen again for the real
one. So a feature has to be supported twice before you can use it: once by your
terminal emulator, once by tmux. Colors go wrong if `TERM` is not set properly,
scrollback is tmux's rather than your terminal's, and a new protocol, like
kitty's graphics protocol, stops at tmux even if your terminal speaks it.

And what do we get in return? Windows and splits, mostly. The [philosophy] of
zmx puts it well:

> By using something like tmux you now have redundant functionality in your dev
> stack: a window manager for your os and a window manager for your terminal.

I already have a window manager I love, so I'm convinced.

What about [Rex], the new terminal from the team behind Ghostty? From a
developer's perspective, I think its architecture is almost the best answer to
the problems it targets. Sessions live on a Rex server, native apps connect to
it, and the two speak a protocol designed for multiplexing. Tabs, splits and
rendering can then happen locally, in a real app, instead of being squeezed
through escape codes. That is quite smart, and it avoids most of the drawbacks
of terminal emulator + ssh + tmux.

But I'm not sold on installing yet another terminal emulator. I want to reach my
devel machine from whatever is at hand: my desktop, my laptop, my phone. With a
Rex server, that means a Rex app on every one of them, and it would have to beat
the best terminal emulator on each platform before I'd switch. On my Linux
desktop, I still prefer kitty.

Should Rex beat all the other terminal emulators in the future, I'd be happy to
see it. But that's almost impossible, because software is full of trade-offs,
and no software can satisfy every user. I just want to trade the other way: any
terminal on one end, plain ssh in between, and something small on the other end
which only keeps sessions alive. Each tool does one thing and does it well, and
together they solve the problem.

That something small is exactly what zmx is, and I've used it every day since.

## To build rmx

Personally, I'm a big fan of [zmx], and I followed its [ssh workflow] guide to
set up mine: one terminal window per session, each running its own ssh.

It works great with a few sessions. When there are many, getting from one to
another becomes the inconvenient part. There are two ways to do it.

The first is to stay in one window. At a shell prompt, `zmx attach other`
switches to the other session directly. But most of the time I'm not at a shell
prompt, I'm in an editor. Then I have to detach, recall the name of the session
I want, and attach to it.

The second is to leave it to the local side, as the guide suggests, and it does
that really well. In [niri] I can put the windows of a project side by side,
and give each project a workspace. kitty can jump between its own
[sessions][kitty sessions] with a couple of keystrokes, too. But then the
arrangement lives on that one machine, while the sessions live on the server.
When I move from my desktop to my laptop, all the sessions are still there, but
which of them belong together, and which is next to which, is gone. I have to
open the windows again, one by one.

So the arrangement should live where the sessions live. That is the idea rmx
started from.

## Design & Philosophy

I kept what [zmx] gets right, and added some hotkeys that I missed, so that I
can switch to other sessions without detaching first.

### Groups, the niri way

I didn't want to learn another layout, so I took the one I use all day. Sessions
sit side by side in a group, and groups are stacked. After the prefix key, the
vim keys move around:

```
┌─ group1:0 ───┐       ┌─ group1:1 ───┐
│ $ ssh devel  │       │ $ btop       │
└──────────────┘       └──────────────┘
                              ↑
                              │ k
┌─ group2:0 ───┐       ╔═ group2:1 ═══╗       ┌─ group2:2 ───┐
│ $ git log    │ ← h ─ ║ $ nvim       ║ ─ l → │ $ cargo test │
└──────────────┘       ╚══════════════╝       └──────────────┘
                              │ j
                              ↓
┌─ group3:0 ───┐       ┌─ group3:1 ───┐
│ $ zola serve │       │ $ zsh        │
└──────────────┘       └──────────────┘
```

`j`/`k` land on the session used last in that group. A group is just the
sessions that share a name, so there is nothing to create or configure.

### A picker rmx knows nothing about

The picker in the screenshot is not part of rmx (though it ships in the repo as
[rmx-select]). Prefix + `s` lends the terminal to whatever command is in
`$RMX_POPUP`, and takes it back when the command exits. So this is already a
picker:

```sh
export RMX_POPUP='rmx attach "$(rmx ls | fzf | cut -f 1)"'
```

Why not build one in? Because a picker is all about taste, and mine is not
yours. It's just a script, so you can change it, or write your own.

### No config file

I want rmx to stay lightweight, and a config file is never just a file: it
brings a format, a parser, and more options over time. rmx draws nothing and
has no splits, so only the prefix key and the popup are left to configure. Two
environment variables are enough for that.

### Nothing special for agents

TTYs were designed for humans. Agents have interfaces that suit them better.
They can still type into a session with `rmx send` and read it with `rmx
history`, like any script, but that's as far as rmx goes. How multiple agents
work together, or which one is waiting for which, is not something a session
manager should worry about.

Nor do they need it to. Today's models are smart enough to make good use of
what the OS already offers, like pipes, files, sockets, exit codes, etc.
Building one more layer for them into rmx would be gilding the lily.

## Architecture

With the help of AI, I quickly learned what is going on under the hood, like
how a TTY/PTY works, what a terminal emulator does with escape codes, and how
keys are encoded. Recommended reading: [The TTY demystified].

```
kitty ── ssh ── rmx attach ──┐
kitty ── ssh ── rmx attach ──┤ rmx.sock
                             │
                        rmx daemon
                        ├─ control thread    knows all groups and sessions
                        ├─ session thread    master ══ slave ── nvim
                        └─ session thread    master ══ slave ── cargo test
```

rmx has a single daemon for all sessions, mostly because of groups. One process
knows them all, so there is nothing to keep in sync. It also saves memory.

Inside the daemon, each session has its own thread, which holds the master, the
connections attached to it, and a [libghostty] terminal that remembers the
screen for the next attach. The control thread only finds or creates a session,
and then hands the connection over to its thread. So sessions share nothing, no
locks are needed, and a noisy build in one doesn't slow down the editor in
another.

The code is split into several crates:

- `rmx-proto`: the protocol spoken over the unix domain socket.
- `rmx-core`: state machines without any I/O.
- `rmx-vt`: a thin wrapper around libghostty.
- `rmx-daemon`: the threads and PTYs above.
- `rmx`: the command itself, with the client, the hotkeys and the popup.

More about the [architecture](https://github.com/uchouT/rmx/blob/main/ARCHITECTURE.md).

## My workflow

zmx's [ssh workflow] works for rmx as it is, just with `rmx attach` instead of
`zmx attach`. In `~/.ssh/config` on my local machine:

```
Host d.*
    Hostname 10.10.10.19
    RemoteCommand rmx attach %k
    RequestTTY yes
    ControlMaster auto
    ControlPath ~/.ssh/sockets/%r@%h-%p
    ControlPersist yes
```

And the picker, in `~/.zshenv` on the devel machine:

```sh
export RMX_POPUP=rmx-select
```

Then `ssh d.blog` takes me right into the group `d.blog`, at the session I used
last. From there I work across a few groups, with the prefix key and the picker,
and rarely need to leave that window.

When I do want a split, I let niri do it. Open another terminal next to this
one, and `ssh d.blog:+` for a new session in the same group.

That's it. I'll write more detailed docs in the future.

[zmx]: https://github.com/neurosnap/zmx
[Rex]: https://www.superlogical.com/rex
[rmx]: https://github.com/uchouT/rmx
[rmx-select]: https://github.com/uchouT/rmx/blob/main/rmx-select
[you might not need tmux]: https://bower.sh/you-might-not-need-tmux
[niri]: https://github.com/YaLTeR/niri
[fzf]: https://github.com/junegunn/fzf
[kitty]: https://sw.kovidgoyal.net/kitty/
[philosophy]: https://zmx.sh/architecture
[ssh workflow]: https://zmx.sh/ssh
[libghostty]: https://mitchellh.com/writing/libghostty-is-coming
[The TTY demystified]: https://www.linusakesson.net/programming/tty/
[kitty sessions]: https://sw.kovidgoyal.net/kitty/sessions/
