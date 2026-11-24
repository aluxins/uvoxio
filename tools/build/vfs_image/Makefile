CC ?= gcc
ifndef MPY_DIR
$(error MPY_DIR is not set)
endif
LFS_DIR := $(MPY_DIR)/lib/littlefs
CFLAGS ?= -O2 -Wall -Wextra -std=c11 -D_FILE_OFFSET_BITS=64
CPPFLAGS += -I$(LFS_DIR)
TARGET := vfs-image
SOURCES := main.c $(LFS_DIR)/lfs2.c $(LFS_DIR)/lfs2_util.c

.PHONY: all clean
all: $(TARGET)

$(TARGET): $(SOURCES) $(LFS_DIR)/lfs2.h $(LFS_DIR)/lfs2_util.h
	$(CC) $(CPPFLAGS) $(CFLAGS) $(SOURCES) -o $@

clean:
	rm -f $(TARGET)
