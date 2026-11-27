import argparse

from .jobs import IngestionJob
from .worker import process


def main() -> None:
    parser = argparse.ArgumentParser(description='Run one TraceMind ingestion job')
    parser.add_argument('github_url')
    parser.add_argument('--repository-id', required=True)
    parser.add_argument('--branch', default='main')
    args = parser.parse_args()
    job = IngestionJob(
        job_id=f'{args.repository_id}-manual',
        repository_id=args.repository_id,
        github_url=args.github_url,
        branch=args.branch,
    )
    print(process(job).model_dump_json(indent=2))


if __name__ == '__main__':
    main()
