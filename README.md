# Code browser

Browse a folder of source code with syntax colour (C#, TypeScript, JavaScript, Rust) and hover tooltips that show a name's
definition and its doc comment. Select lines of code and leave a comment; an AI assistant such as Claude Code can read the comments from a file and reply.

```sh
python3 serve.py /path/to/folder [port]      # default port 8766; reachable only from this computer
python3 build.py /path/to/folder out.html    # a one-off page with no comments
```

- **Hover** a dotted name: its definition, doc comment and where it lives. Click to open the definition. The browser's back button works.
- **Comment:** select lines, press *Comment*. Comments are saved in `comments/<folder name>.json`. Claude replies with
  `POST /comments/<id>/replies` (see the top of `serve.py`). The page refreshes every few seconds.
- **Never read:** folders named `seeds`, `data`, `corpus`, `corpora`, `fixtures`, `db`, build output, dependencies, and file names that look
  like secrets. Only C#, TypeScript, JavaScript, Rust and Markdown files are embedded. Add to `SKIPPED_FOLDERS` in `build.py` if needed.
- No network use: the page loads nothing from outside. The tokenizer is a colouring scanner, not a parser, so odd syntax can be mis-coloured.
- Comments are saved on your machine only: `comments/*.json` is git-ignored, so notes about your code never travel with this tool.

## License

MIT. See [LICENSE](LICENSE).
