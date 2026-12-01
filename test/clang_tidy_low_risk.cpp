#include <vector>

class Base {
 public:
  virtual int value() const = 0;
};

class Derived : public Base {
 public:
  int value() const { return 1; }
};

int low_risk_diagnostics(const std::vector<int>& values, bool enabled) {
  int* value = 0;
  if (values.size() == 0) {
    delete value;
  }
  if (enabled == true) {
    return *value;
  }
  return 0;
}

int main() {
  Derived value;
  return value.value();
}
