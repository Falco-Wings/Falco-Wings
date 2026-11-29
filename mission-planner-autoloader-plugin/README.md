# Mission Planner Autoloader

Automatically builds a drone survey mission for a patrol area and loads it into Mission Planner.

![Patrol area](../docs/patrol_area2.png)

## How it works

1. The patrol area is received as four corner points.
2. A coverage route over the area is planned automatically.
3. The mission appears in Mission Planner, ready for review.
4. The operator checks it and uploads it to the drone.

## Components

- [`mission-autoloader`](mission-autoloader/README.md): plans the mission
- [`mission-planner-plugin`](mission-planner-plugin/README.md): loads it into Mission Planner

Nothing is sent to the drone automatically.
