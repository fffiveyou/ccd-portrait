"""Explicit provider dispatcher. Existing OpenAI commands remain unchanged."""
import argparse
import openai_edit
import gemini_edit


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__, add_help=False)
    parser.add_argument('--provider', required=True, choices=('openai','gemini'))
    args, rest=parser.parse_known_args(argv)
    adapter={'openai':openai_edit,'gemini':gemini_edit}[args.provider]
    return adapter.main(rest)


if __name__=='__main__':
    raise SystemExit(main())
