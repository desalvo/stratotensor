// SPDX-License-Identifier: EUPL-1.2
#![deny(unsafe_op_in_unsafe_fn)]
//! Safe ownership wrapper for the experimental StratoTensor ABI v1.
use std::{ffi::c_void, ptr::NonNull};
extern "C" {
    fn strato_abi_version() -> u32;
    fn strato_kernel_supported(kernel: i32) -> i32;
    fn strato_q4_create(rows: usize, cols: usize, weights: *const f32, count: usize,
                        budget: usize, out: *mut *mut c_void) -> i32;
    fn strato_q4_matvec(matrix: *const c_void, x: *const f32, count: usize,
                        y: *mut f32, output_count: usize, kernel: i32) -> i32;
    fn strato_q4_destroy(matrix: *mut c_void);
}
#[repr(i32)]
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Kernel { Scalar=0, Avx2=1, Avx512=2, Neon=3, Auto=4 }
impl Kernel {
    pub fn supported(self) -> bool {
        // SAFETY: ABI accepts an integer value, no pointer.
        unsafe { strato_kernel_supported(self as i32) != 0 }
    }
}
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Error { Invalid, Limit, Unsupported, AbiMismatch, Internal }
fn status(code: i32) -> Result<(),Error> {
    match code {0=>Ok(()),1=>Err(Error::Invalid),2=>Err(Error::Limit),
        3=>Err(Error::Unsupported),_=>Err(Error::Internal)}
}
pub struct Q4Matrix { handle: NonNull<c_void>, rows: usize, cols: usize }
impl Q4Matrix {
    pub fn new(rows:usize,cols:usize,weights:&[f32],budget:usize)->Result<Self,Error> {
        // SAFETY: version query has no arguments.
        if unsafe { strato_abi_version() } != 1 {return Err(Error::AbiMismatch);}
        if rows==0 || cols==0 || rows.checked_mul(cols)!=Some(weights.len()) {
            return Err(Error::Invalid);
        }
        let mut p=std::ptr::null_mut();
        // SAFETY: slice is readable for count and output points to a local pointer.
        // ABI copies weights and transfers ownership of a successful handle.
        status(unsafe {strato_q4_create(rows,cols,weights.as_ptr(),weights.len(),budget,&mut p)})?;
        let handle=NonNull::new(p).ok_or(Error::Internal)?;
        Ok(Self{handle,rows,cols})
    }
    pub fn matvec(&self,x:&[f32],kernel:Kernel)->Result<Vec<f32>,Error> {
        if x.len()!=self.cols {return Err(Error::Invalid);}
        let mut y=Vec::new();
        y.try_reserve_exact(self.rows).map_err(|_|Error::Limit)?;
        y.resize(self.rows,0.0);
        // SAFETY: owned handle lives for self; input and output are valid nonoverlapping slices.
        status(unsafe {strato_q4_matvec(self.handle.as_ptr(),x.as_ptr(),x.len(),
            y.as_mut_ptr(),y.len(),kernel as i32)})?;
        Ok(y)
    }
}
impl Drop for Q4Matrix {
    fn drop(&mut self) {
        // SAFETY: unique owned handle, destroyed exactly once.
        unsafe {strato_q4_destroy(self.handle.as_ptr())}
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn native_round_trip() {
        let w=vec![7.0;33];
        assert!(matches!(Q4Matrix::new(1,33,&w,1),Err(Error::Limit)));
        let m=Q4Matrix::new(1,33,&w,4096).unwrap();
        let x=vec![1.0;33];
        assert_eq!(m.matvec(&x,Kernel::Scalar).unwrap(),vec![231.0]);
        assert_eq!(m.matvec(&x[..32],Kernel::Auto),Err(Error::Invalid));
        for k in [Kernel::Avx2,Kernel::Avx512,Kernel::Neon,Kernel::Auto] {
            if k.supported() {assert_eq!(m.matvec(&x,k).unwrap(),vec![231.0]);}
            else {assert_eq!(m.matvec(&x,k),Err(Error::Unsupported));}
        }
    }
}
