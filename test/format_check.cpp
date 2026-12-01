#include <string>

namespace format_check {
class Sample {
public:
    Sample(const std::string &value) : value_(value) {
        int a = 10;
        if (a == 10) {
            int b = 5
        };
    }
    const std::string &value() const { return value_; }

private:
    std::string value_;
};
} // namespace format_check

int main() {
    format_check::Sample sample{"ci"};
    return sample.value().empty() ? 1 : 0;
}
