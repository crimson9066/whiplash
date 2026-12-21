use std::fs;
use std::io;
use std::path::Path;

pub fn read_public_file(root: &Path, name: &str) -> io::Result<Vec<u8>> {
    if Path::new(name).is_absolute() || name.split('/').any(|part| part == "..") {
        return Err(io::Error::new(io::ErrorKind::PermissionDenied, "outside root"));
    }
    fs::read(root.join(name))
}
