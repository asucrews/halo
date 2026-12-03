#include "cst3530_touchscreen.h"

#include "esphome/core/helpers.h"
#include "esphome/core/log.h"

namespace esphome::cst3530 {

static const char *const TAG = "cst3530.touchscreen";

static constexpr uint8_t MAX_POINTS = 5;
static constexpr uint32_t CMD_READ_POINTS = 0xD0070000;  // then read 9 bytes (+5 per extra point)
static constexpr uint32_t CMD_ACK_POINTS = 0xD00002AB;   // release the report buffer
static constexpr uint32_t CMD_READ_INFO = 0xD0030000;    // then read 50 bytes
static constexpr uint32_t CMD_LP_OFF = 0xD0000400;       // disable low-power I2C
static constexpr uint32_t CMD_NORMAL_0 = 0xD0000000;
static constexpr uint32_t CMD_NORMAL_1 = 0xD0000C00;
static constexpr uint32_t CMD_NORMAL_2 = 0xD0000100;

bool CST3530Touchscreen::write_cmd_(uint32_t cmd) {
  uint8_t b[4] = {(uint8_t) (cmd >> 24), (uint8_t) (cmd >> 16), (uint8_t) (cmd >> 8), (uint8_t) cmd};
  return this->write(b, sizeof(b)) == i2c::ERROR_OK;
}

bool CST3530Touchscreen::read_info_() {
  uint8_t buf[50];
  for (int retry = 0; retry < 5; retry++) {
    this->write_cmd_(CMD_LP_OFF);
    delay(1);
    this->write_cmd_(CMD_LP_OFF);
    if (this->write_cmd_(CMD_READ_INFO) && this->read(buf, sizeof(buf)) == i2c::ERROR_OK && buf[2] == 0xCA &&
        buf[3] == 0xCA) {
      this->chip_type_ = encode_uint32(buf[3], buf[2], buf[1], buf[0]);
      this->fw_version_ = encode_uint32(buf[35], buf[34], buf[33], buf[32]);
      this->res_x_ = encode_uint16(buf[29], buf[28]);
      this->res_y_ = encode_uint16(buf[31], buf[30]);
      return true;
    }
    delay(2);
  }
  return false;
}

void CST3530Touchscreen::setup() {
  if (this->reset_pin_ != nullptr) {
    this->reset_pin_->setup();
    this->reset_pin_->digital_write(false);
    delay(8);
    this->reset_pin_->digital_write(true);
    delay(50);
  }
  if (this->interrupt_pin_ != nullptr) {
    this->interrupt_pin_->pin_mode(gpio::FLAG_INPUT | gpio::FLAG_PULLUP);
    this->interrupt_pin_->setup();
    this->attach_interrupt_(this->interrupt_pin_, gpio::INTERRUPT_FALLING_EDGE);
  }

  this->info_ok_ = this->read_info_();
  // Normal (reporting) mode.
  this->write_cmd_(CMD_LP_OFF);
  delay(1);
  this->write_cmd_(CMD_LP_OFF);
  this->write_cmd_(CMD_NORMAL_0);
  this->write_cmd_(CMD_NORMAL_1);
  this->write_cmd_(CMD_NORMAL_2);

  if (this->x_raw_max_ == 0) {
    this->x_raw_max_ = (this->info_ok_ && this->res_x_ > 0) ? this->res_x_ : this->display_->get_native_width();
  }
  if (this->y_raw_max_ == 0) {
    this->y_raw_max_ = (this->info_ok_ && this->res_y_ > 0) ? this->res_y_ : this->display_->get_native_height();
  }
}

void CST3530Touchscreen::update_touches() {
  uint8_t buf[9 + (MAX_POINTS - 1) * 5];

  if (!this->write_cmd_(CMD_READ_POINTS) || this->read(buf, 9) != i2c::ERROR_OK) {
    this->status_set_warning(LOG_STR("Failed to communicate"));
    return;
  }
  this->status_clear_warning();

  const uint8_t report_type = buf[2];  // 0xFF points, 0xF0 gesture, 0xE0 proximity
  const uint8_t fingers = buf[3] & 0x0F;
  const uint8_t keys = buf[3] >> 4;
  const uint8_t total = fingers + keys;
  bool valid = report_type == 0xFF && total > 0 && total <= MAX_POINTS;
  if (valid && total > 1 && this->read(&buf[9], (total - 1) * 5) != i2c::ERROR_OK)
    valid = false;
  if (valid) {
    uint16_t sum = 0x55;
    for (uint8_t i = 0; i < total * 5; i++)
      sum += buf[4 + i];
    valid = sum == encode_uint16(buf[1], buf[0]);
  }
  this->write_cmd_(CMD_ACK_POINTS);

  if (!valid)
    return;  // no touch (or a bad frame): the base class releases
  for (uint8_t i = 0; i < fingers; i++) {
    const uint8_t *p = &buf[(keys + i) * 5 + 4];
    const uint8_t id = p[4] & 0x0F;
    const uint8_t event = p[4] >> 4;  // 0 = lifted
    if (event == 0)
      continue;
    const uint16_t x = p[0] | ((uint16_t) (p[3] & 0x0F) << 8);
    const uint16_t y = p[1] | ((uint16_t) (p[3] & 0xF0) << 4);
    this->add_raw_touch_position_(id, x, y, p[2]);
  }
}

void CST3530Touchscreen::dump_config() {
  ESP_LOGCONFIG(TAG, "CST3530 Touchscreen:");
  LOG_I2C_DEVICE(this);
  LOG_PIN("  Interrupt Pin: ", this->interrupt_pin_);
  LOG_PIN("  Reset Pin: ", this->reset_pin_);
  if (this->info_ok_) {
    ESP_LOGCONFIG(TAG,
                  "  Chip type: 0x%08" PRIX32 "\n"
                  "  Firmware: 0x%08" PRIX32 "\n"
                  "  Reported resolution: %u x %u",
                  this->chip_type_, this->fw_version_, this->res_x_, this->res_y_);
  } else {
    ESP_LOGCONFIG(TAG, "  Chip info: not read (controller did not answer)");
  }
  ESP_LOGCONFIG(TAG,
                "  Raw max: %d x %d",
                this->x_raw_max_, this->y_raw_max_);
}

}  // namespace esphome::cst3530
