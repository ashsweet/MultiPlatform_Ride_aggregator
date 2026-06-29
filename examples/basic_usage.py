"""
Basic usage examples for the Ride Aggregator Agent.
"""
import asyncio
from ride_aggregator import RideAggregatorAgent, RideRequest, RideOption, UserPreferences
from ride_aggregator.core.models import Location, Priority, Provider
from ride_aggregator.nlp.parser import RequestParser
from ride_aggregator.core.async_agent import AsyncRideAggregatorAgent


def example_natural_language():
    """Parse a natural language request and find rides."""
    parser = RequestParser(use_llm=False)

    user_input = "Get me a ride from Connaught Place to IGI Airport. Prioritize speed, keep it under 400"
    request = parser.parse(user_input)

    print(f"Parsed Request:")
    print(f"  Pickup: {request.pickup.address}")
    print(f"  Dropoff: {request.dropoff.address}")
    print(f"  Priority: {request.preferences.priority.value}")
    print(f"  Max Price: {request.preferences.max_price}")

    agent = RideAggregatorAgent()
    result = agent.run(request)

    if result.get("decision"):
        print(f"\n{result['decision'].explanation}")
        print(f"\nDeep Link: {result['decision'].deep_link}")
    else:
        print(f"\nErrors: {result.get('errors', [])}")


def example_explicit_request():
    """Create a request with explicit parameters."""
    request = RideRequest(
        pickup=Location(address="Connaught Place, New Delhi"),
        dropoff=Location(address="Indira Gandhi International Airport Terminal 3"),
        preferences=UserPreferences(
            priority=Priority.SPEED,
            max_price=500,
            max_wait_time_minutes=10,
            excluded_providers=[Provider.RAPIDO],
        ),
    )

    agent = RideAggregatorAgent()
    result = agent.run(request)

    if result.get("decision"):
        decision = result["decision"]
        recommended = decision.recommended.option

        print(f"Recommended: {recommended.provider.value}")
        print(f"Price: INR {recommended.effective_price}")
        print(f"ETA: {recommended.eta_minutes} minutes")
        print(f"Vehicle: {recommended.vehicle_type}")
        print(f"\nDeep Link: {decision.deep_link}")

        if decision.alternatives:
            print("\nAlternatives:")
            for alt in decision.alternatives:
                opt = alt.option
                print(f"  - {opt.provider.value}: INR {opt.effective_price}, {opt.eta_minutes} min")


async def example_async_agent():
    """Use the async agent for better performance."""
    request = RideRequest(
        pickup=Location(address="Cyber Hub, Gurugram"),
        dropoff=Location(address="Huda City Centre Metro Station"),
        preferences=UserPreferences(
            priority=Priority.COST,
            max_price=200,
        ),
    )

    agent = AsyncRideAggregatorAgent()
    result = await agent.run(request)

    if result.get("decision"):
        print(result["decision"].explanation)


if __name__ == "__main__":
    print("=" * 60)
    print("Example 1: Natural Language Request")
    print("=" * 60)
    example_natural_language()

    print("\n" + "=" * 60)
    print("Example 2: Explicit Request")
    print("=" * 60)
    example_explicit_request()

    print("\n" + "=" * 60)
    print("Example 3: Async Agent")
    print("=" * 60)
    asyncio.run(example_async_agent())
