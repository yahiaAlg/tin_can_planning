#!/usr/bin/env bash
# Refresh the English catalogs after adding or changing texts, then compile them.
# Needs GNU gettext (xgettext, msgfmt): `apt install gettext` / `brew install gettext`.
# Texts are written in French in the code; locale/en/LC_MESSAGES/*.po holds the English translation (msgstr).
set -euo pipefail
cd "$(dirname "$0")/.."
python manage.py makemessages -l en -d django   -i staticfiles -i "*/tests/*" -i "*/migrations/*" -i "*/management/*" --no-wrap --no-obsolete
python manage.py makemessages -l en -d djangojs -i staticfiles --no-wrap --no-obsolete
echo "Now translate the empty msgstr entries (grep -B3 'msgstr \"\"' locale/en/LC_MESSAGES/*.po), then:"
python manage.py compilemessages
