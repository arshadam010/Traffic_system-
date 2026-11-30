/*
 * Four-way smart traffic-light demo.
 *
 * Command from Python:
 *   CYCLE <direction> <green_seconds>
 *
 * Example:
 *   CYCLE 3 25
 */

const byte RED = 0;
const byte YELLOW = 1;
const byte GREEN = 2;

// Direction 1: D2/D3/D4
// Direction 2: D5/D6/D7
// Direction 3: D8/D9/D10
// Direction 4: D11/D12/D13
const byte LIGHTS[4][3] = {
  {2, 3, 4},
  {5, 6, 7},
  {8, 9, 10},
  {11, 12, 13}
};

const unsigned long ALL_RED_MS = 1000;
const unsigned long YELLOW_MS = 3000;

const int MIN_GREEN_SECONDS = 15;
const int MAX_GREEN_SECONDS = 60;

enum SignalState {
  IDLE_ALL_RED,
  PRE_GREEN,
  GREEN_LIGHT,
  YELLOW_LIGHT
};

SignalState state = IDLE_ALL_RED;

byte activeDirection = 0;
unsigned long greenDurationMs = 0;
unsigned long stateStartedAt = 0;

void allRed() {
  for (byte direction = 0; direction < 4; direction++) {
    digitalWrite(LIGHTS[direction][RED], HIGH);
    digitalWrite(LIGHTS[direction][YELLOW], LOW);
    digitalWrite(LIGHTS[direction][GREEN], LOW);
  }
}

void showGreen(byte direction) {
  allRed();

  digitalWrite(LIGHTS[direction][RED], LOW);
  digitalWrite(LIGHTS[direction][GREEN], HIGH);
}

void showYellow(byte direction) {
  allRed();

  digitalWrite(LIGHTS[direction][RED], LOW);
  digitalWrite(LIGHTS[direction][YELLOW], HIGH);
}

void beginCycle(int direction, int seconds) {
  if (direction < 1 || direction > 4) {
    Serial.println("ERROR: direction must be 1 to 4");
    return;
  }

  activeDirection = direction - 1;

  seconds = constrain(seconds, MIN_GREEN_SECONDS, MAX_GREEN_SECONDS);
  greenDurationMs = (unsigned long)seconds * 1000UL;

  state = PRE_GREEN;
  stateStartedAt = millis();

  allRed();

  Serial.print("PRE_GREEN direction ");
  Serial.print(direction);
  Serial.print(" for ");
  Serial.println(seconds);
}

void updateLights() {
  unsigned long elapsed = millis() - stateStartedAt;

  if (state == PRE_GREEN && elapsed >= ALL_RED_MS) {
    state = GREEN_LIGHT;
    stateStartedAt = millis();

    showGreen(activeDirection);

    Serial.print("GREEN direction ");
    Serial.println(activeDirection + 1);
  }

  else if (state == GREEN_LIGHT && elapsed >= greenDurationMs) {
    state = YELLOW_LIGHT;
    stateStartedAt = millis();

    showYellow(activeDirection);

    Serial.print("YELLOW direction ");
    Serial.println(activeDirection + 1);
  }

  else if (state == YELLOW_LIGHT && elapsed >= YELLOW_MS) {
    state = IDLE_ALL_RED;
    stateStartedAt = millis();

    allRed();
    Serial.println("READY");
  }
}

void handleCommand(String command) {
  command.trim();

  if (!command.startsWith("CYCLE ")) {
    Serial.println("ERROR: use CYCLE <direction> <seconds>");
    return;
  }

  if (state != IDLE_ALL_RED) {
    Serial.println("BUSY");
    return;
  }

  int firstSpace = command.indexOf(' ', 6);

  if (firstSpace == -1) {
    Serial.println("ERROR: use CYCLE <direction> <seconds>");
    return;
  }

  int direction = command.substring(6, firstSpace).toInt();
  int seconds = command.substring(firstSpace + 1).toInt();

  beginCycle(direction, seconds);
}

void setup() {
  for (byte direction = 0; direction < 4; direction++) {
    for (byte colour = 0; colour < 3; colour++) {
      pinMode(LIGHTS[direction][colour], OUTPUT);
    }
  }

  allRed();

  Serial.begin(9600);
  Serial.setTimeout(50);

  Serial.println("FOUR_WAY_SIGNAL_READY");
}

void loop() {
  updateLights();

  if (Serial.available()) {
    handleCommand(Serial.readStringUntil('\n'));
  }
}