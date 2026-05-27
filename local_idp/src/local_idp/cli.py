from __future__ import annotations

import argparse
import sys

from local_idp.config import ConfigError
from local_idp.discovery import DiscoveryError, create_config_from_solved_exam
from local_idp.document_io import DocumentInputError
from local_idp.env import load_env_files
from local_idp.openai_client import OpenAIClientError
from local_idp.pipeline import run_correction


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="idp-local")
    subparsers = parser.add_subparsers(dest="command", required=True)

    correct = subparsers.add_parser("correct", help="Correct an exam locally")
    correct.add_argument("--input", required=True, help="PDF or image input")
    correct.add_argument("--config", required=True, help="Exam YAML/JSON config")
    correct.add_argument("--output", required=True, help="Output directory")
    correct.add_argument(
        "--env",
        required=False,
        help="Optional .env file. Defaults to .env in the current tree or local_idp/.env",
    )

    create_config = subparsers.add_parser(
        "create-config",
        help="Generate a draft exam config from a solved or teacher-corrected exam",
    )
    create_config.add_argument(
        "--solved-exam",
        required=True,
        help="Solved/corrected PDF or image used as the source of truth",
    )
    create_config.add_argument(
        "--output",
        required=True,
        help="Output YAML/JSON file, or directory where <exam-id>.yaml will be written",
    )
    create_config.add_argument(
        "--exam-id",
        required=False,
        help="Stable config id, for example fyq_1bach_tema1",
    )
    create_config.add_argument(
        "--subject",
        required=False,
        help="Optional subject hint, for example 'Fisica y Quimica'",
    )
    create_config.add_argument(
        "--level",
        required=False,
        help="Optional level hint, for example '1 Bachillerato'",
    )
    create_config.add_argument(
        "--language",
        default="es",
        help="Config language. Default: es",
    )
    create_config.add_argument(
        "--model",
        default="gpt-5.4-mini",
        help="OpenAI model used for OCR and config discovery. Default: gpt-5.4-mini",
    )
    create_config.add_argument(
        "--env",
        required=False,
        help="Optional .env file. Defaults to .env in the current tree or local_idp/.env",
    )

    args = parser.parse_args(argv)
    if args.command == "correct":
        try:
            load_env_files(args.env)
            run_correction(
                input_path=args.input,
                config_path=args.config,
                output_dir=args.output,
            )
        except (ConfigError, DocumentInputError, OpenAIClientError, ValueError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        return 0
    if args.command == "create-config":
        try:
            load_env_files(args.env)
            output = create_config_from_solved_exam(
                solved_exam_path=args.solved_exam,
                output_path=args.output,
                exam_id=args.exam_id,
                subject=args.subject,
                level=args.level,
                language=args.language,
                model=args.model,
            )
        except (ConfigError, DiscoveryError, DocumentInputError, OpenAIClientError, ValueError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        print(f"Created config: {output}")
        print(f"Review report: {output.with_suffix('.discovery.md')}")
        return 0
    parser.error(f"Unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
