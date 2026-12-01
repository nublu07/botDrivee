import requests

def get_route_data(start_coords, end_coords, distance=None):
    # Mock return for OSRM/OpenStreetMap
    if distance is not None:
        return {"distance": distance, "duration": 20, "traffic_score": 1.2}
    return {"distance": 12.5, "duration": 20, "traffic_score": 1.2}
