import argparse
import sys
from pathlib import Path

from ride_aggregator.core.agent import RideAggregatorAgent
from ride_aggregator.core.models import RideRequest, Location, UserPreferences, Priority
from ride_aggregator.nlp.parser import RequestParser
from ride_aggregator.core.config import get_config, AppConfig, set_config
from ride_aggregator.core.logging import configure_logging, get_logger


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Ride Aggregator Agent - Find the best ride across multiple platforms",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  ride-agent "Get me a ride from Connaught Place to the airport. Prioritize speed, keep it under 400"
  ride-agent --pickup "Connaught Place" --dropoff "IGI Airport Terminal 3" --max-price 400 --priority speed
  ride-agent --interactive
        """,
    )

    parser.add_argument(
        "query",
        nargs="?",
        help="Natural language ride request",
    )

    parser.add_argument(
        "--pickup",
        "-p",
        help="Pickup location address",
    )

    parser.add_argument(
        "--dropoff",
        "-d",
        help="Drop-off location address",
    )

    parser.add_argument(
        "--max-price",
        type=float,
        help="Maximum price budget in INR",
    )

    parser.add_argument(
        "--priority",
        choices=["speed", "cost", "balanced"],
        default="balanced",
        help="Optimization priority (default: balanced)",
    )

    parser.add_argument(
        "--exclude",
        nargs="+",
        choices=["uber", "ola", "rapido", "indrive"],
        help="Providers to exclude",
    )

    parser.add_argument(
        "--interactive",
        "-i",
        action="store_true",
        help="Run in interactive mode",
    )

    parser.add_argument(
        "--env-file",
        type=Path,
        help="Path to .env file",
    )

    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Enable verbose logging",
    )

    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Run browser in non-headless mode for debugging",
    )

    return parser.parse_args()


def create_request_from_args(args: argparse.Namespace) -> RideRequest:
    from ride_aggregator.core.models import Provider

    priority_map = {
        "speed": Priority.SPEED,
        "cost": Priority.COST,
        "balanced": Priority.BALANCED,
    }

    provider_map = {
        "uber": Provider.UBER,
        "ola": Provider.OLA,
        "rapido": Provider.RAPIDO,
        "indrive": Provider.INDRIVE,
    }

    excluded = []
    if args.exclude:
        excluded = [provider_map[p] for p in args.exclude]

    preferences = UserPreferences(
        priority=priority_map[args.priority],
        max_price=args.max_price,
        excluded_providers=excluded,
    )

    return RideRequest(
        pickup=Location(address=args.pickup),
        dropoff=Location(address=args.dropoff),
        preferences=preferences,
    )


def run_interactive() -> None:
    configure_logging("INFO")
    logger = get_logger("cli")

    print("\nRide Aggregator Agent - Interactive Mode")
    print("=" * 50)
    print("Enter your ride request in natural language.")
    print("Type 'quit' or 'exit' to stop.\n")

    parser = RequestParser(use_llm=True)
    agent = RideAggregatorAgent()

    while True:
        try:
            user_input = input("You: ").strip()

            if not user_input:
                continue

            if user_input.lower() in ("quit", "exit", "q"):
                print("Goodbye!")
                break

            request = parser.parse(user_input)

            print(f"\nParsed Request:")
            print(f"  Pickup: {request.pickup.address}")
            print(f"  Dropoff: {request.dropoff.address}")
            print(f"  Priority: {request.preferences.priority.value}")
            if request.preferences.max_price:
                print(f"  Max Price: INR {request.preferences.max_price}")
            print("\nSearching for rides...\n")

            result = agent.run(request)

            if result.get("decision"):
                decision = result["decision"]
                print("\n" + decision.explanation)
                print(f"\nDeep Link: {decision.deep_link}")
            else:
                errors = result.get("errors", [])
                if errors:
                    print(f"\nErrors encountered: {', '.join(errors)}")
                else:
                    print("\nNo rides found.")

            print("\n" + "-" * 50 + "\n")

        except KeyboardInterrupt:
            print("\n\nInterrupted. Goodbye!")
            break
        except Exception as e:
            logger.error("interactive_error", error=str(e))
            print(f"\nError: {e}\n")


def main() -> int:
    args = parse_args()

    if args.env_file:
        config = AppConfig.from_env(args.env_file)
        set_config(config)
    else:
        config = get_config()

    if args.verbose:
        config.log_level = "DEBUG"
        set_config(config)

    if args.no_browser:
        config.browser.headless = False
        set_config(config)

    configure_logging(config.log_level)
    logger = get_logger("cli")

    if args.interactive:
        run_interactive()
        return 0

    request: RideRequest

    if args.query:
        parser = RequestParser(use_llm=True)
        request = parser.parse(args.query)
    elif args.pickup and args.dropoff:
        request = create_request_from_args(args)
    else:
        print("Error: Provide either a natural language query or --pickup and --dropoff arguments")
        print("Use --help for usage information")
        return 1

    logger.info(
        "request_created",
        pickup=request.pickup.address,
        dropoff=request.dropoff.address,
    )

    print(f"\nSearching rides from {request.pickup.address} to {request.dropoff.address}")
    print(f"Priority: {request.preferences.priority.value}")
    if request.preferences.max_price:
        print(f"Budget: INR {request.preferences.max_price}")
    print("\n")

    agent = RideAggregatorAgent()
    result = agent.run(request)

    if result.get("decision"):
        decision = result["decision"]
        print(decision.explanation)
        print(f"\nDeep Link: {decision.deep_link}")
        return 0
    else:
        errors = result.get("errors", [])
        if errors:
            print(f"Errors: {', '.join(errors)}")
        else:
            print("No rides found.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
