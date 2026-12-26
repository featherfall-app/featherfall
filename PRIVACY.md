# Privacy

In hands-free mode the microphone stays on, but speech is turned into text on
your PC. Nothing is sent until you say "Featherfall", press the hotkey, or make
something that sounds like a request within about 8 seconds after an answer.

A request can send its text, the names and contents of on-screen controls, and
a screenshot of your main screen to the AI provider you chose, using your own
API key. Unclear sentences also send the titles of open windows and the name of
the last file. Dictation is typed on your PC and not sent. Password box contents are never read.

With the Chrome extension, the names of buttons and links and the text of the web page you ask about can be
part of a request too. It's off on banks, payment, password and sign-in pages. Between requests Featherfall looks at
which window is in front and what its buttons are called; that stays on your PC. A request also sends the names of
the files in the folder you have open, of files that appeared in the last half hour, and of the desktop when it's in front. With Excel in front,
the first line of the sheet and its size go along too. When a tool reads your open
Word document or slides to answer you, that text goes to the AI provider.

Pictures of the screen are never saved: they are in memory for a moment and then gone. When Featherfall found a button by
looking, it keeps the place and a fingerprint of it (brain/looks.json), no picture.

Text of recent conversations, including earlier sessions, is saved on your PC
(brain/memory.json) and may be sent with a request. So is what you tell it about yourself, and your own e-mail address when
your mailbox is open (brain/facts.json). It also notes which programs are slow to read and where the quick AI needed help
(brain/slow_windows.json, brain/who_helps.json: names from window titles, never sent). Steps of tasks that worked are saved in
brain/learned_tasks.json, and wordings it learned in brain/my_words.json. Say "forget everything" to
erase it. Use --push-to-talk to keep the
microphone off until you press the hotkey.

Press Esc twice or Ctrl+Shift+X at any time to stop everything.
